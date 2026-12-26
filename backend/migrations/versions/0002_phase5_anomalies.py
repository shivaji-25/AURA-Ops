"""Phase 5 anomalies table integrated with services, incidents, and evidence_references.

Revision ID: 0002_phase5_anomalies
Revises: 0001_phase4_foundation
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0002_phase5_anomalies"
down_revision: Union[str, None] = "0001_phase4_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "anomalies",
        sa.Column("anomaly_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("service_id", PK_BIGINT, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("evidence_id", PK_BIGINT, nullable=True),
        sa.Column("signal_type", sa.String(length=24), nullable=False, server_default="METRIC"),
        sa.Column("metric_or_event_key", sa.String(length=128), nullable=False),
        sa.Column("detector_name", sa.String(length=32), nullable=False),
        sa.Column("detector_version", sa.String(length=64), nullable=False),
        sa.Column("observed_value", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("baseline_value", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("expected_range", sa.String(length=128), nullable=True),
        sa.Column("anomaly_score", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("configured_threshold", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="LOW"),
        sa.Column("observation_window", sa.String(length=16), nullable=False, server_default="30m"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("data_quality_status", sa.String(length=24), nullable=False, server_default="VALID"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("external_ref", sa.String(length=512), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("detected_at", UTC_DATETIME, nullable=False),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["service_id"], ["services.service_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_references.evidence_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("anomaly_id"),
    )
    op.create_index("idx_anomalies_service_time", "anomalies", ["service_id", "detected_at"])
    op.create_index("idx_anomalies_incident", "anomalies", ["incident_id"])
    op.create_index("idx_anomalies_dedup", "anomalies", ["service_id", "metric_or_event_key", "detector_name", "detected_at"])
    op.create_index("ix_anomalies_dedup_key", "anomalies", ["dedup_key"])


def downgrade() -> None:
    op.drop_table("anomalies")
