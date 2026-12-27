from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ...core.passwords import hash_password
from ...core.security import Principal
from ...database import get_db
from ...models.user import AuraOpsUser
from ...services import AuditService
from ..deps import require_admin

router = APIRouter(prefix="/users", tags=["users"])

_ASSIGNABLE_ROLES = {"VIEWER", "OPERATOR", "APPROVER", "ADMIN"}


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern="^[a-zA-Z0-9._-]+$")
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=256)
    role: str = Field(default="VIEWER")


class UpdateUserRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None


class UserDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_by: str
    created_at: datetime
    last_login_at: datetime | None = None


@router.get("", response_model=list[UserDto], summary="List AURA-Ops user accounts (ADMIN only)")
def list_users(
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserDto]:
    return [UserDto.model_validate(u) for u in db.query(AuraOpsUser).order_by(AuraOpsUser.user_id).all()]


@router.post("", response_model=UserDto, status_code=status.HTTP_201_CREATED, summary="Create user account (ADMIN only)")
def create_user(
    req: CreateUserRequest,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserDto:
    role_val = req.role.upper()
    if role_val not in _ASSIGNABLE_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role '{req.role}'. Allowed: {sorted(_ASSIGNABLE_ROLES)}")
    uname = req.username.strip().lower()
    email = req.email.strip().lower()
    exists = db.query(AuraOpsUser).filter(or_(AuraOpsUser.username == uname, AuraOpsUser.email == email)).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Username or email already exists.")

    user = AuraOpsUser(
        username=uname,
        email=email,
        password_hash=hash_password(req.password),
        role=role_val,
        is_active=True,
        created_by=principal.subject,
    )
    db.add(user)
    db.flush()
    AuditService(db).record(
        actor_id=principal.subject,
        actor_role=principal.role.value,
        event_type="USER_CREATED",
        entity_type="aura_ops_user",
        entity_id=str(user.user_id),
        outcome="SUCCESS",
        metadata={"username": uname, "role": role_val},
    )
    db.commit()
    db.refresh(user)
    return UserDto.model_validate(user)


@router.patch("/{user_id}", response_model=UserDto, summary="Update user role or active status (ADMIN only)")
def update_user(
    user_id: int,
    req: UpdateUserRequest,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserDto:
    user = db.query(AuraOpsUser).filter(AuraOpsUser.user_id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found.")
    if user.username == principal.subject and req.is_active is False:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account.")
    if req.role is not None:
        role_val = req.role.upper()
        if role_val not in _ASSIGNABLE_ROLES:
            raise HTTPException(status_code=400, detail=f"Invalid role '{req.role}'.")
        if user.username == principal.subject and role_val != "ADMIN":
            raise HTTPException(status_code=400, detail="Administrators cannot remove their own ADMIN role.")
    removing_admin = (
        user.role == "ADMIN"
        and user.is_active
        and ((req.role is not None and req.role.upper() != "ADMIN") or req.is_active is False)
    )
    if removing_admin:
        active_admins = (
            db.query(AuraOpsUser)
            .filter(AuraOpsUser.role == "ADMIN", AuraOpsUser.is_active.is_(True))
            .count()
        )
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="Cannot remove or deactivate the last active administrator.")
    if req.role is not None:
        user.role = req.role.upper()
    if req.is_active is not None:
        user.is_active = req.is_active

    AuditService(db).record(
        actor_id=principal.subject,
        actor_role=principal.role.value,
        event_type="USER_UPDATED",
        entity_type="aura_ops_user",
        entity_id=str(user.user_id),
        outcome="SUCCESS",
        metadata={"role": user.role, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return UserDto.model_validate(user)
