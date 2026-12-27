from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ...core.config import Settings, get_settings
from ...core.passwords import hash_password, needs_rehash, verify_password
from ...core.rate_limit import enforce_rate_limit, login_limiter
from ...core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    Principal,
    Role,
    create_access_token,
    decode_access_token,
    extract_token_and_source,
    get_current_principal,
)
from ...database import get_db
from ...schemas.responses import LogoutResponse
from ...models.user import AuraOpsUser, RevokedToken
from ...services import AuditService

router = APIRouter(prefix="/auth", tags=["auth"])
_opt_bearer = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=160, description="Username or email")
    password: str = Field(min_length=1, max_length=256)


class AuthUserResponse(BaseModel):
    user_id: int | None = None
    username: str
    email: str | None = None
    role: str
    is_active: bool = True
    csrf_token: str | None = None
    expires_in_minutes: int | None = None


@router.post("/login", response_model=AuthUserResponse, summary="Authenticate with username/email and password")
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    cfg: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    enforce_rate_limit(login_limiter, request, "auth_login")

    ident = req.identifier.strip().lower()
    user = (
        db.query(AuraOpsUser)
        .filter(or_(AuraOpsUser.username == ident, AuraOpsUser.email == ident))
        .first()
    )
    audit = AuditService(db)
    if user is None or not verify_password(req.password, user.password_hash):
        audit.record(
            actor_id=ident[:64],
            actor_role="ANONYMOUS",
            event_type="AUTH_LOGIN_FAILED",
            entity_type="aura_ops_user",
            entity_id=ident[:64],
            outcome="DENIED",
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username/email or password.")

    if not user.is_active:
        audit.record(
            actor_id=user.username,
            actor_role=user.role,
            event_type="AUTH_LOGIN_BLOCKED",
            entity_type="aura_ops_user",
            entity_id=str(user.user_id),
            outcome="DENIED",
            metadata={"reason": "inactive_account"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is deactivated.")

    if str(user.role).upper() == Role.SYSTEM_AGENT.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Internal engine identity cannot sign in as a human user.",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(req.password)

    csrf_token = secrets.token_hex(24)
    jti = secrets.token_hex(16)
    ttl = cfg.aura_jwt_ttl_minutes
    token = create_access_token(
        user.username,
        Role(user.role),
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
        ttl_minutes=ttl,
        jti=jti,
        csrf=csrf_token,
    )
    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    audit.record(
        actor_id=user.username,
        actor_role=user.role,
        event_type="AUTH_LOGIN_SUCCESS",
        entity_type="aura_ops_user",
        entity_id=str(user.user_id),
        outcome="SUCCESS",
        metadata={"method": "password_argon2id"},
    )
    db.commit()

    is_prod = cfg.app_env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="strict",
        secure=is_prod,
        max_age=ttl * 60,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="strict",
        secure=is_prod,
        max_age=ttl * 60,
        path="/",
    )
    return AuthUserResponse(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        csrf_token=csrf_token,
        expires_in_minutes=ttl,
    )


@router.post("/logout", response_model=LogoutResponse, summary="Logout and revoke current session token")
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_opt_bearer),
    cfg: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token, _ = extract_token_and_source(request, credentials)
    if token:
        try:
            claims = decode_access_token(
                token,
                secret=cfg.aura_jwt_secret,
                issuer=cfg.aura_jwt_issuer,
                audience=cfg.aura_jwt_audience,
            )
            jti = claims.get("jti")
            exp_ts = claims.get("exp")
            if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is None:
                exp_dt = datetime.fromtimestamp(float(exp_ts), tz=timezone.utc).replace(tzinfo=None)
                db.add(RevokedToken(jti=str(jti), expires_at=exp_dt))
                AuditService(db).record(
                    actor_id=str(claims.get("sub", "unknown"))[:64],
                    actor_role=str(claims.get("role", "UNKNOWN")),
                    event_type="AUTH_LOGOUT",
                    entity_type="session",
                    entity_id=str(jti)[:64],
                    outcome="SUCCESS",
                    metadata={},
                )
                db.commit()
        except ValueError:
            pass

    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthUserResponse, summary="Return currently authenticated user profile")
def get_me(
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    user = db.query(AuraOpsUser).filter(AuraOpsUser.username == principal.subject).first()
    csrf = request.cookies.get(CSRF_COOKIE_NAME)
    if user is None:
        return AuthUserResponse(username=principal.subject, role=principal.role.value, is_active=True, csrf_token=csrf)
    return AuthUserResponse(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        csrf_token=csrf,
    )
