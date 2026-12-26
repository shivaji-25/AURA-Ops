from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class RemediationAction(Base):
    """Persisted remediation recommendation / policy evaluation (SIMULATION_ONLY)."""

    __tablename__ = "remediation_actions"
    __table_args__ = (
        UniqueConstraint("recommendation_uid", name="uk_rem_action_uid"),
        Index("idx_rem_action_incident", "incident_id", "created_at"),
    )

    action_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    recommendation_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("incidents.incident_id", ondelete="CASCADE"), nullable=False)
    rca_analysis_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_code: Mapped[str] = mapped_column(String(64), nullable=False)
    target_service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="SIMULATION_ONLY")
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="RECOMMENDED")
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False, default=Decimal("0"))
    risk_factors_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    blast_radius_status: Mapped[str] = mapped_column(String(32), nullable=False)
    blast_radius_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    policy_decision: Mapped[str] = mapped_column(String(48), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="policy-v1.0")
    policy_reason: Mapped[str] = mapped_column(Text, nullable=False)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence_json: Mapped[list] = mapped_column(JSON, nullable=False)
    required_additional_evidence_json: Mapped[list] = mapped_column(JSON, nullable=False)
    binding_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)


class RecoveryApproval(Base):
    """Bound, expirable human approval record with separation-of-duties metadata."""

    __tablename__ = "recovery_approvals"
    __table_args__ = (
        UniqueConstraint("approval_uid", name="uk_rec_approval_uid"),
        Index("idx_rec_approval_action", "action_id", "status"),
    )

    approval_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    approval_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    action_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("remediation_actions.action_id", ondelete="CASCADE"), nullable=False)
    incident_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("incidents.incident_id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    binding_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="policy-v1.0")
    requested_by: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)


class RecoveryExecution(Base):
    """Strictly SIMULATION_ONLY execution record (never mutates real infrastructure)."""

    __tablename__ = "recovery_executions"
    __table_args__ = (
        UniqueConstraint("execution_uid", name="uk_rec_exec_uid"),
        UniqueConstraint("idempotency_key", name="uk_rec_exec_idem"),
        Index("idx_rec_exec_action", "action_id", "started_at"),
    )

    rec_execution_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    execution_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    action_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("remediation_actions.action_id", ondelete="CASCADE"), nullable=False)
    incident_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("incidents.incident_id", ondelete="CASCADE"), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="SIMULATION_ONLY")
    scenario: Mapped[str] = mapped_column(String(48), nullable=False, default="SIMULATED_SUCCESS")
    status: Mapped[str] = mapped_column(String(48), nullable=False)
    rollback_outcome: Mapped[str] = mapped_column(String(48), nullable=False, default="NONE")
    duration_ms: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    simulated_post_state_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    result_summary: Mapped[str] = mapped_column(Text, nullable=False)
    executed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    finished_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)


class RecoveryVerification(Base):
    """Post-recovery verification snapshot (always SIMULATED_VERIFICATION in Phase 9)."""

    __tablename__ = "recovery_verifications"
    __table_args__ = (
        Index("idx_rec_verif_exec", "rec_execution_id"),
    )

    verification_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    rec_execution_id: Mapped[int] = mapped_column(PK_BIGINT, ForeignKey("recovery_executions.rec_execution_id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(48), nullable=False)
    observation_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="SIMULATED_VERIFICATION")
    health_check_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    metrics_stable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    invariants_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    verified_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    verified_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
