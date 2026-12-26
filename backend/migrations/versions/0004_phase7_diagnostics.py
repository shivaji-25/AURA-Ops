"""Phase 7 diagnostic_sessions and probe_executions tables.

Revision ID: 0004_phase7_diagnostics
Revises: 0003_phase6_rca
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0004_phase7_diagnostics"
down_revision: Union[str, None] = "0003_phase6_rca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "diagnostic_sessions",
        sa.Column("id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("rca_analysis_id", sa.String(length=64), nullable=True),
        sa.Column("strategy", sa.String(length=32), nullable=False, server_default="IG_OVER_COST"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="COMPLETED"),
        sa.Column("stopping_reason", sa.String(length=64), nullable=True),
        sa.Column("belief_provenance", sa.String(length=32), nullable=False, server_default="PRIOR_BASED"),
        sa.Column("initial_entropy_bits", sa.Numeric(precision=8, scale=6), nullable=False, server_default="0"),
        sa.Column("final_entropy_bits", sa.Numeric(precision=8, scale=6), nullable=False, server_default="0"),
        sa.Column("entropy_reduction_bits", sa.Numeric(precision=8, scale=6), nullable=False, server_default="0"),
        sa.Column("probes_executed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cost_spent", sa.Numeric(precision=10, scale=4), nullable=False, server_default="0"),
        sa.Column("initial_beliefs_json", sa.JSON(), nullable=False),
        sa.Column("final_beliefs_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("started_at", UTC_DATETIME, nullable=False),
        sa.Column("finished_at", UTC_DATETIME, nullable=True),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", name="uk_diag_session_id"),
    )
    op.create_index("idx_diag_session_incident", "diagnostic_sessions", ["incident_id", "started_at"])

    op.create_table(
        "probe_executions",
        sa.Column("execution_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("session_ref_id", PK_BIGINT, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("evidence_id", PK_BIGINT, nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("probe_code", sa.String(length=64), nullable=False),
        sa.Column("target_service", sa.String(length=64), nullable=False),
        sa.Column("selection_policy", sa.String(length=32), nullable=False, server_default="IG_OVER_COST"),
        sa.Column("expected_ig_bits", sa.Numeric(precision=8, scale=6), nullable=True),
        sa.Column("estimated_cost", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("measured_cost", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("utility_score", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("entropy_before_bits", sa.Numeric(precision=8, scale=6), nullable=False),
        sa.Column("entropy_after_bits", sa.Numeric(precision=8, scale=6), nullable=False),
        sa.Column("outcome_label", sa.String(length=32), nullable=False),
        sa.Column("exec_status", sa.String(length=24), nullable=False),
        sa.Column("duration_ms", sa.Numeric(precision=10, scale=2), nullable=False, server_default="0"),
        sa.Column("volume_bytes", sa.Integer(), nullable=False, default=0),
        sa.Column("summary_redacted", sa.Text(), nullable=False),
        sa.Column("alternatives_json", sa.JSON(), nullable=False),
        sa.Column("likelihood_version", sa.String(length=64), nullable=False),
        sa.Column("cost_version", sa.String(length=64), nullable=False),
        sa.Column("executed_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("executed_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["session_ref_id"], ["diagnostic_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_references.evidence_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("execution_id"),
        sa.UniqueConstraint("idempotency_key", name="uk_probe_exec_idem"),
    )
    op.create_index("idx_probe_exec_incident_time", "probe_executions", ["incident_id", "executed_at"])


def downgrade() -> None:
    op.drop_table("probe_executions")
    op.drop_table("diagnostic_sessions")
