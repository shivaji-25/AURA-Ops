"""Phase 9 remediation_actions, recovery_approvals, recovery_executions & recovery_verifications tables.

Revision ID: 0006_phase9_remediation
Revises: 0005_phase8_invariants
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0006_phase9_remediation"
down_revision: Union[str, None] = "0005_phase8_invariants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "remediation_actions",
        sa.Column("action_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("recommendation_uid", sa.String(length=64), nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("rca_analysis_id", sa.String(length=64), nullable=True),
        sa.Column("action_code", sa.String(length=64), nullable=False),
        sa.Column("target_service_name", sa.String(length=64), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False, server_default="SIMULATION_ONLY"),
        sa.Column("status", sa.String(length=48), nullable=False, server_default="RECOMMENDED"),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("risk_score", sa.Numeric(precision=6, scale=4), nullable=False, server_default="0"),
        sa.Column("risk_factors_json", sa.JSON(), nullable=False),
        sa.Column("blast_radius_status", sa.String(length=32), nullable=False),
        sa.Column("blast_radius_json", sa.JSON(), nullable=False),
        sa.Column("policy_decision", sa.String(length=48), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="policy-v1.0"),
        sa.Column("policy_reason", sa.Text(), nullable=False),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("supporting_evidence_json", sa.JSON(), nullable=False),
        sa.Column("required_additional_evidence_json", sa.JSON(), nullable=False),
        sa.Column("binding_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("action_id"),
        sa.UniqueConstraint("recommendation_uid", name="uk_rem_action_uid"),
    )
    op.create_index("idx_rem_action_incident", "remediation_actions", ["incident_id", "created_at"])

    op.create_table(
        "recovery_approvals",
        sa.Column("approval_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("approval_uid", sa.String(length=64), nullable=False),
        sa.Column("action_id", PK_BIGINT, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("binding_hash", sa.String(length=64), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False, server_default="policy-v1.0"),
        sa.Column("requested_by", sa.String(length=64), nullable=False),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("expires_at", UTC_DATETIME, nullable=False),
        sa.Column("decided_at", UTC_DATETIME, nullable=True),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["action_id"], ["remediation_actions.action_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("approval_id"),
        sa.UniqueConstraint("approval_uid", name="uk_rec_approval_uid"),
    )
    op.create_index("idx_rec_approval_action", "recovery_approvals", ["action_id", "status"])

    op.create_table(
        "recovery_executions",
        sa.Column("rec_execution_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("execution_uid", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("action_id", PK_BIGINT, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False, server_default="SIMULATION_ONLY"),
        sa.Column("scenario", sa.String(length=48), nullable=False, server_default="SIMULATED_SUCCESS"),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("rollback_outcome", sa.String(length=48), nullable=False, server_default="NONE"),
        sa.Column("duration_ms", sa.Numeric(precision=10, scale=2), nullable=False, server_default="0"),
        sa.Column("simulated_post_state_json", sa.JSON(), nullable=False),
        sa.Column("result_summary", sa.Text(), nullable=False),
        sa.Column("executed_by", sa.String(length=64), nullable=False),
        sa.Column("started_at", UTC_DATETIME, nullable=False),
        sa.Column("finished_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["action_id"], ["remediation_actions.action_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("rec_execution_id"),
        sa.UniqueConstraint("execution_uid", name="uk_rec_exec_uid"),
        sa.UniqueConstraint("idempotency_key", name="uk_rec_exec_idem"),
    )
    op.create_index("idx_rec_exec_action", "recovery_executions", ["action_id", "started_at"])

    op.create_table(
        "recovery_verifications",
        sa.Column("verification_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("rec_execution_id", PK_BIGINT, nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("observation_kind", sa.String(length=32), nullable=False, server_default="SIMULATED_VERIFICATION"),
        sa.Column("health_check_passed", sa.Boolean(), nullable=True),
        sa.Column("metrics_stable", sa.Boolean(), nullable=True),
        sa.Column("invariants_passed", sa.Boolean(), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("verified_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("verified_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["rec_execution_id"], ["recovery_executions.rec_execution_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("verification_id"),
    )
    op.create_index("idx_rec_verif_exec", "recovery_verifications", ["rec_execution_id"])


def downgrade() -> None:
    op.drop_table("recovery_verifications")
    op.drop_table("recovery_executions")
    op.drop_table("recovery_approvals")
    op.drop_table("remediation_actions")
