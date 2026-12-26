"""Phase 6 RCA tables: rca_analyses and root_cause_candidates.

Revision ID: 0003_phase6_rca
Revises: 0002_phase5_anomalies
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0003_phase6_rca"
down_revision: Union[str, None] = "0002_phase5_anomalies"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "rca_analyses",
        sa.Column("id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("analysis_id", sa.String(length=64), nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("iteration_no", sa.Integer(), nullable=False),
        sa.Column("analysis_status", sa.String(length=32), nullable=False, server_default="COMPLETED"),
        sa.Column("graph_version", sa.String(length=32), nullable=False),
        sa.Column("ranking_version", sa.String(length=32), nullable=False),
        sa.Column("explanation_json", sa.JSON(), nullable=False),
        sa.Column("timings_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id", name="uk_rca_analysis_id"),
        sa.UniqueConstraint("incident_id", "iteration_no", name="uk_rca_incident_iter"),
    )
    op.create_index("idx_rca_analyses_incident_time", "rca_analyses", ["incident_id", "created_at"])

    op.create_table(
        "root_cause_candidates",
        sa.Column("candidate_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("analysis_ref_id", PK_BIGINT, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=False),
        sa.Column("service_id", PK_BIGINT, nullable=True),
        sa.Column("cause_code", sa.String(length=128), nullable=False),
        sa.Column("cause_category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("rank_position", sa.Integer(), nullable=False),
        sa.Column("raw_score", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column("probability", sa.Numeric(precision=6, scale=5), nullable=True),
        sa.Column("evidence_coverage", sa.Numeric(precision=5, scale=4), nullable=False, server_default="0"),
        sa.Column("causal_status", sa.String(length=32), nullable=False, server_default="CORRELATED"),
        sa.Column("is_symptom_location", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_tied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("score_breakdown", sa.JSON(), nullable=False),
        sa.Column("supporting_evidence_json", sa.JSON(), nullable=False),
        sa.Column("contradicting_evidence_json", sa.JSON(), nullable=False),
        sa.Column("missing_evidence_json", sa.JSON(), nullable=False),
        sa.Column("unresolved_questions_json", sa.JSON(), nullable=False),
        sa.Column("iteration_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["analysis_ref_id"], ["rca_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["service_id"], ["services.service_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("candidate_id"),
        sa.UniqueConstraint("incident_id", "iteration_no", "cause_code", name="uk_rcc_iter"),
    )
    op.create_index("idx_rcc_incident_iter", "root_cause_candidates", ["incident_id", "iteration_no", "rank_position"])


def downgrade() -> None:
    op.drop_table("root_cause_candidates")
    op.drop_table("rca_analyses")
