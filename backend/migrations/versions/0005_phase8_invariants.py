"""Phase 8 behavioral_invariants and invariant_evaluations tables.

Revision ID: 0005_phase8_invariants
Revises: 0004_phase7_diagnostics
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0005_phase8_invariants"
down_revision: Union[str, None] = "0004_phase7_diagnostics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "behavioral_invariants",
        sa.Column("invariant_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("invariant_code", sa.String(length=32), nullable=False),
        sa.Column("phase0_alias", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("target_service_id", PK_BIGINT, nullable=True),
        sa.Column("primary_service_name", sa.String(length=64), nullable=False),
        sa.Column("workflow", sa.String(length=64), nullable=False),
        sa.Column("availability", sa.String(length=32), nullable=False),
        sa.Column("conditions_json", sa.JSON(), nullable=False),
        sa.Column("required_sources_json", sa.JSON(), nullable=False),
        sa.Column("source_file_ref", sa.String(length=255), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("is_baseline_known", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("evaluation_window_sec", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("grace_period_sec", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["target_service_id"], ["services.service_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("invariant_id"),
        sa.UniqueConstraint("invariant_code", name="uk_behavioral_inv_code"),
    )
    op.create_index("idx_behavioral_inv_service", "behavioral_invariants", ["target_service_id", "is_enabled"])

    op.create_table(
        "invariant_evaluations",
        sa.Column("evaluation_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("evaluation_uid", sa.String(length=64), nullable=False),
        sa.Column("invariant_id", PK_BIGINT, nullable=True),
        sa.Column("invariant_code", sa.String(length=32), nullable=False),
        sa.Column("invariant_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("service_id", PK_BIGINT, nullable=True),
        sa.Column("service_name", sa.String(length=64), nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("anomaly_id", PK_BIGINT, nullable=True),
        sa.Column("evidence_id", PK_BIGINT, nullable=True),
        sa.Column("workflow", sa.String(length=64), nullable=False),
        sa.Column("workflow_ref", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("anomaly_kind", sa.String(length=32), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("expected_condition", sa.Text(), nullable=False),
        sa.Column("observed_summary", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("data_quality", sa.String(length=24), nullable=False, server_default="VALID"),
        sa.Column("evidence_refs_json", sa.JSON(), nullable=False),
        sa.Column("violation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("infrastructure_status", sa.String(length=24), nullable=False, server_default="UNKNOWN"),
        sa.Column("source_type", sa.String(length=24), nullable=False, server_default="LIVE_API"),
        sa.Column("trigger_source", sa.String(length=32), nullable=False, default="MANUAL"),
        sa.Column("duration_ms", sa.Numeric(precision=10, scale=2), nullable=False, server_default="0"),
        sa.Column("dedup_key", sa.String(length=128), nullable=True),
        sa.Column("evaluated_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["invariant_id"], ["behavioral_invariants.invariant_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["service_id"], ["services.service_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["anomaly_id"], ["anomalies.anomaly_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_references.evidence_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("evaluation_id"),
        sa.UniqueConstraint("evaluation_uid", name="uk_inv_eval_uid"),
    )
    op.create_index("idx_inv_eval_code_time", "invariant_evaluations", ["invariant_code", "evaluated_at"])
    op.create_index("idx_inv_eval_status", "invariant_evaluations", ["status", "evaluated_at"])
    op.create_index("idx_inv_eval_incident", "invariant_evaluations", ["incident_id"])
    op.create_index("idx_inv_eval_dedup", "invariant_evaluations", ["dedup_key"])


def downgrade() -> None:
    op.drop_table("invariant_evaluations")
    op.drop_table("behavioral_invariants")
