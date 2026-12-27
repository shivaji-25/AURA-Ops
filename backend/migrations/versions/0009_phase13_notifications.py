"""Add additive incident_notifications and notification_deliveries tables.

Revision ID: 0009_phase13_notifications
Revises: 0008_realtime_service_health
Create Date: 2026-12-27

NOTE: Do NOT apply to shared live MySQL aura_ops without explicit approval.
Least-privilege grants required AFTER applying to MySQL:
  GRANT SELECT, INSERT, UPDATE ON `aura_ops`.`incident_notifications` TO 'aura_ops_app'@'%';
  GRANT SELECT, INSERT ON `aura_ops`.`notification_deliveries` TO 'aura_ops_app'@'%';
(No DELETE grant needed on notification_deliveries to preserve delivery audit history.)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0009_phase13_notifications"
down_revision: Union[str, None] = "0008_realtime_service_health"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "incident_notifications",
        sa.Column("notification_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("notification_uid", sa.String(length=48), nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("service_name", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="HIGH"),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary_redacted", sa.Text(), nullable=False),
        sa.Column("impact_summary", sa.String(length=300), nullable=True),
        sa.Column("suspected_cause", sa.String(length=200), nullable=True),
        sa.Column("recommended_action", sa.String(length=120), nullable=True),
        sa.Column("recovery_risk", sa.String(length=16), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("approval_id", PK_BIGINT, nullable=True),
        sa.Column("evidence_refs_json", sa.JSON(), nullable=True),
        sa.Column("destination_role", sa.String(length=32), nullable=False, server_default="ADMIN"),
        sa.Column("channel", sa.String(length=24), nullable=False, server_default="IN_APP"),
        sa.Column("delivery_status", sa.String(length=24), nullable=False, server_default="DELIVERED"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("next_retry_at", UTC_DATETIME, nullable=True),
        sa.Column("acknowledged_by", sa.String(length=64), nullable=True),
        sa.Column("acknowledged_at", UTC_DATETIME, nullable=True),
        sa.Column("escalated_at", UTC_DATETIME, nullable=True),
        sa.Column("first_observed_at", UTC_DATETIME, nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.Column("updated_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("notification_id"),
        sa.UniqueConstraint("notification_uid"),
        sa.UniqueConstraint("dedup_key", name="uk_inc_notif_dedup"),
    )
    op.create_index("idx_inc_notif_unread_sev", "incident_notifications", ["acknowledged_at", "severity", "created_at"])
    op.create_index("idx_inc_notif_incident", "incident_notifications", ["incident_id", "created_at"])
    op.create_index("idx_inc_notif_delivery", "incident_notifications", ["delivery_status", "next_retry_at"])

    op.create_table(
        "notification_deliveries",
        sa.Column("delivery_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("notification_id", PK_BIGINT, nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("provider_message_id", sa.String(length=128), nullable=True),
        sa.Column("error_redacted", sa.String(length=255), nullable=True),
        sa.Column("attempted_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["notification_id"], ["incident_notifications.notification_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("delivery_id"),
    )
    op.create_index("idx_notif_deliv_notif_time", "notification_deliveries", ["notification_id", "attempted_at"])


def downgrade() -> None:
    op.drop_index("idx_notif_deliv_notif_time", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("idx_inc_notif_delivery", table_name="incident_notifications")
    op.drop_index("idx_inc_notif_incident", table_name="incident_notifications")
    op.drop_index("idx_inc_notif_unread_sev", table_name="incident_notifications")
    op.drop_table("incident_notifications")
