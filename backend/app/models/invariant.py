from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class BehavioralInvariant(Base):
    """Persisted, versioned registry of verified MyCineBook behavioral invariants."""

    __tablename__ = "behavioral_invariants"
    __table_args__ = (
        UniqueConstraint("invariant_code", name="uk_behavioral_inv_code"),
        Index("idx_behavioral_inv_service", "target_service_id", "is_enabled"),
    )

    invariant_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    invariant_code: Mapped[str] = mapped_column(String(32), nullable=False)
    phase0_alias: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    target_service_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="SET NULL"),
        nullable=True,
    )
    primary_service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow: Mapped[str] = mapped_column(String(64), nullable=False)
    availability: Mapped[str] = mapped_column(String(32), nullable=False)
    conditions_json: Mapped[list] = mapped_column(JSON, nullable=False)
    required_sources_json: Mapped[list] = mapped_column(JSON, nullable=False)
    source_file_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    is_baseline_known: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evaluation_window_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    grace_period_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    target_service = relationship("Service")


class InvariantEvaluation(Base):
    """Historical snapshot of a single behavioral invariant evaluation."""

    __tablename__ = "invariant_evaluations"
    __table_args__ = (
        UniqueConstraint("evaluation_uid", name="uk_inv_eval_uid"),
        Index("idx_inv_eval_code_time", "invariant_code", "evaluated_at"),
        Index("idx_inv_eval_status", "status", "evaluated_at"),
        Index("idx_inv_eval_incident", "incident_id"),
    )

    evaluation_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    evaluation_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    invariant_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("behavioral_invariants.invariant_id", ondelete="SET NULL"),
        nullable=True,
    )
    invariant_code: Mapped[str] = mapped_column(String(32), nullable=False)
    invariant_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    service_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="SET NULL"),
        nullable=True,
    )
    service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="SET NULL"),
        nullable=True,
    )
    anomaly_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("anomalies.anomaly_id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("evidence_references.evidence_id", ondelete="SET NULL"),
        nullable=True,
    )
    workflow: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    anomaly_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_condition: Mapped[str] = mapped_column(Text, nullable=False)
    observed_summary: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    data_quality: Mapped[str] = mapped_column(String(24), nullable=False, default="VALID")
    evidence_refs_json: Mapped[list] = mapped_column(JSON, nullable=False)
    violation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    infrastructure_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    source_type: Mapped[str] = mapped_column(String(24), nullable=False, default="LIVE_API")
    trigger_source: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL")
    duration_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    evaluated_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    invariant = relationship("BehavioralInvariant")
    service = relationship("Service")
    incident = relationship("Incident")
    anomaly = relationship("Anomaly")
    evidence = relationship("EvidenceReference")
