from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class EvidenceReference(Base):
    """Compact, sanitized pointer to external telemetry (never raw payloads)."""

    __tablename__ = "evidence_references"
    __table_args__ = (
        UniqueConstraint("incident_id", "payload_hash", name="uk_evidence_incident_hash"),
        Index("idx_evidence_incident_stance", "incident_id", "stance"),
        Index("idx_evidence_service_time", "service_id", "observed_at"),
        Index("idx_evidence_hash", "payload_hash"),
    )

    evidence_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    incident_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="SET NULL"),
        nullable=True,
    )
    service_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="SET NULL"),
        nullable=True,
    )
    candidate_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    stance: Mapped[str] = mapped_column(String(24), nullable=False, default="SUPPORTING")
    external_system: Mapped[str] = mapped_column(String(24), nullable=False)
    external_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    summary_redacted: Mapped[str] = mapped_column(Text, nullable=False)

    # Normalized telemetry descriptors (nullable: missing telemetry is NEVER converted to 0)
    metric_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metric_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    severity: Mapped[str | None] = mapped_column(String(16), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    span_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="VALID")

    weight_contribution: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    observed_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    incident = relationship("Incident", back_populates="evidence_items")
    service = relationship("Service")
