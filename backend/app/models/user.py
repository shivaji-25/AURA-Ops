from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class AuraOpsUser(Base):
    """Isolated AURA-Ops dashboard/API user account (separate from MyCineBook users)."""

    __tablename__ = "aura_ops_users"
    __table_args__ = (
        UniqueConstraint("username", name="uk_aura_users_username"),
        UniqueConstraint("email", name="uk_aura_users_email"),
        Index("idx_aura_users_role_active", "role", "is_active"),
    )

    user_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="VIEWER")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    last_login_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)


class RevokedToken(Base):
    """Server-side JWT jti revocation list supporting secure logout and invalidation."""

    __tablename__ = "revoked_tokens"
    __table_args__ = (Index("idx_revoked_tokens_exp", "expires_at"),)

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
