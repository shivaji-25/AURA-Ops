from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class AuditEvent(Base):
    """Append-only tamper-evident audit event chained via SHA-256."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("idx_audit_incident_time", "incident_id", "created_at"),
        Index("idx_audit_entity", "entity_type", "entity_id"),
        Index("idx_audit_event_type", "event_type", "created_at"),
    )

    audit_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    incident_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False, default="SUCCESS")
    metadata_redacted: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    incident = relationship("Incident", back_populates="audit_events")
