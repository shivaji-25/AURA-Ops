from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class DiagnosticSession(Base):
    """Persisted Uncertainty-Guided Active Observability diagnostic session."""

    __tablename__ = "diagnostic_sessions"
    __table_args__ = (
        UniqueConstraint("session_id", name="uk_diag_session_id"),
        Index("idx_diag_session_incident", "incident_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )
    rca_analysis_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strategy: Mapped[str] = mapped_column(String(32), nullable=False, default="IG_OVER_COST")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    stopping_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    belief_provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="PRIOR_BASED")
    initial_entropy_bits: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False, default=Decimal("0"))
    final_entropy_bits: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False, default=Decimal("0"))
    entropy_reduction_bits: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False, default=Decimal("0"))
    probes_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cost_spent: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0"))
    initial_beliefs_json: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    final_beliefs_json: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    started_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    finished_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)

    executions: Mapped[list["ProbeExecution"]] = relationship(
        "ProbeExecution", back_populates="session", cascade="all, delete-orphan"
    )


class ProbeExecution(Base):
    """Persisted record of each safe read-only diagnostic probe execution."""

    __tablename__ = "probe_executions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uk_probe_exec_idem"),
        Index("idx_probe_exec_incident_time", "incident_id", "executed_at"),
    )

    execution_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    session_ref_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )
    evidence_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("evidence_references.evidence_id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    probe_code: Mapped[str] = mapped_column(String(64), nullable=False)
    target_service: Mapped[str] = mapped_column(String(64), nullable=False)
    selection_policy: Mapped[str] = mapped_column(String(32), nullable=False, default="IG_OVER_COST")
    expected_ig_bits: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    measured_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    utility_score: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    entropy_before_bits: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    entropy_after_bits: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    outcome_label: Mapped[str] = mapped_column(String(32), nullable=False)
    exec_status: Mapped[str] = mapped_column(String(24), nullable=False)
    duration_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    volume_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    alternatives_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    likelihood_version: Mapped[str] = mapped_column(String(64), nullable=False)
    cost_version: Mapped[str] = mapped_column(String(64), nullable=False)
    executed_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    executed_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    session = relationship("DiagnosticSession", back_populates="executions")
