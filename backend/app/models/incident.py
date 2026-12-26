from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class Incident(Base):
    """Incident container and validated lifecycle state machine."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("incident_key", name="uk_incidents_key"),
        Index("idx_incidents_status_started", "status", "started_at"),
        Index("idx_incidents_service", "primary_service_id"),
        Index("idx_incidents_run", "run_id"),
    )

    incident_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    incident_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL_TEST")
    primary_service_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="SET NULL"),
        nullable=True,
    )
    correlation_window_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    current_entropy: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    top_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    is_baseline_known: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    started_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    resolved_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    updated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME,
        nullable=False,
        default=utc_now_naive,
        onupdate=utc_now_naive,
    )

    primary_service = relationship("Service", back_populates="incidents")
    evidence_items = relationship("EvidenceReference", back_populates="incident")
    audit_events = relationship("AuditEvent", back_populates="incident")
