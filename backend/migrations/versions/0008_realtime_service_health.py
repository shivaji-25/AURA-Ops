"""Add real-time service health metadata columns and service_health_history table.

Revision ID: 0008_realtime_service_health
Revises: 0007_phase12b_auth_users
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0008_realtime_service_health"
down_revision: Union[str, None] = "0007_phase12b_auth_users"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.add_column("services", sa.Column("health_reason", sa.String(length=255), nullable=True))
    op.add_column("services", sa.Column("health_source", sa.String(length=64), nullable=True))
    op.add_column("services", sa.Column("last_checked_at", UTC_DATETIME, nullable=True))
    op.add_column("services", sa.Column("last_success_at", UTC_DATETIME, nullable=True))
    op.add_column("services", sa.Column("last_failure_at", UTC_DATETIME, nullable=True))
    op.add_column(
        "services",
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "services",
        sa.Column("consecutive_successes", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("services", sa.Column("telemetry_freshness", sa.String(length=24), nullable=True))

    op.create_table(
        "service_health_history",
        sa.Column("history_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("service_id", PK_BIGINT, nullable=False),
        sa.Column("service_name", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=16), nullable=True),
        sa.Column("new_status", sa.String(length=16), nullable=False),
        sa.Column("health_reason", sa.String(length=255), nullable=True),
        sa.Column("health_source", sa.String(length=64), nullable=True),
        sa.Column("telemetry_freshness", sa.String(length=24), nullable=True),
        sa.Column("downtime_seconds", sa.Integer(), nullable=True),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("observed_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["service_id"], ["services.service_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("history_id"),
    )
    op.create_index("idx_svc_health_hist_svc_obs", "service_health_history", ["service_id", "observed_at"])
    op.create_index("idx_svc_health_hist_obs", "service_health_history", ["observed_at"])


def downgrade() -> None:
    op.drop_index("idx_svc_health_hist_obs", table_name="service_health_history")
    op.drop_index("idx_svc_health_hist_svc_obs", table_name="service_health_history")
    op.drop_table("service_health_history")

    op.drop_column("services", "telemetry_freshness")
    op.drop_column("services", "consecutive_successes")
    op.drop_column("services", "consecutive_failures")
    op.drop_column("services", "last_failure_at")
    op.drop_column("services", "last_success_at")
    op.drop_column("services", "last_checked_at")
    op.drop_column("services", "health_source")
    op.drop_column("services", "health_reason")
