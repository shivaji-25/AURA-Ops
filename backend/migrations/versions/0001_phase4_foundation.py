"""Phase 4 foundation tables: services, incidents, evidence_references, audit_events.

Revision ID: 0001_phase4_foundation
Revises:
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0001_phase4_foundation"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK_BIGINT = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
UTC_DATETIME = sa.DateTime(timezone=False).with_variant(mysql.DATETIME(fsp=3), "mysql")


def upgrade() -> None:
    op.create_table(
        "services",
        sa.Column("service_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("service_type", sa.String(length=24), nullable=False),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("gateway_route", sa.String(length=128), nullable=True),
        sa.Column("is_internal_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("criticality_tier", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("dependency_names", sa.JSON(), nullable=False),
        sa.Column("telemetry_sources", sa.JSON(), nullable=False),
        sa.Column("health_status", sa.String(length=16), nullable=False, server_default="UNKNOWN"),
        sa.Column("last_seen_at", UTC_DATETIME, nullable=True),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.PrimaryKeyConstraint("service_id"),
        sa.UniqueConstraint("name", name="uk_services_name"),
    )
    op.create_index("idx_services_tier", "services", ["criticality_tier"])

    op.create_table(
        "incidents",
        sa.Column("incident_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("incident_key", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("source", sa.String(length=24), nullable=False, server_default="MANUAL_TEST"),
        sa.Column("primary_service_id", PK_BIGINT, nullable=True),
        sa.Column("correlation_window_key", sa.String(length=128), nullable=True),
        sa.Column("current_entropy", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("top_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("is_baseline_known", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("started_at", UTC_DATETIME, nullable=False),
        sa.Column("resolved_at", UTC_DATETIME, nullable=True),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.Column("updated_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["primary_service_id"], ["services.service_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("incident_id"),
        sa.UniqueConstraint("incident_key", name="uk_incidents_key"),
    )
    op.create_index("idx_incidents_status_started", "incidents", ["status", "started_at"])
    op.create_index("idx_incidents_service", "incidents", ["primary_service_id"])
    op.create_index("idx_incidents_run", "incidents", ["run_id"])

    op.create_table(
        "evidence_references",
        sa.Column("evidence_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("service_id", PK_BIGINT, nullable=True),
        sa.Column("candidate_id", PK_BIGINT, nullable=True),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("stance", sa.String(length=24), nullable=False, server_default="SUPPORTING"),
        sa.Column("external_system", sa.String(length=24), nullable=False),
        sa.Column("external_ref", sa.String(length=512), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("summary_redacted", sa.Text(), nullable=False),
        sa.Column("metric_name", sa.String(length=128), nullable=True),
        sa.Column("metric_value", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=True),
        sa.Column("trace_id", sa.String(length=64), nullable=True),
        sa.Column("span_id", sa.String(length=32), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column("data_quality_status", sa.String(length=24), nullable=False, server_default="VALID"),
        sa.Column("weight_contribution", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("observed_at", UTC_DATETIME, nullable=False),
        sa.Column("collected_at", UTC_DATETIME, nullable=False),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["service_id"], ["services.service_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("evidence_id"),
        sa.UniqueConstraint("incident_id", "payload_hash", name="uk_evidence_incident_hash"),
    )
    op.create_index("idx_evidence_incident_stance", "evidence_references", ["incident_id", "stance"])
    op.create_index("idx_evidence_service_time", "evidence_references", ["service_id", "observed_at"])
    op.create_index("idx_evidence_hash", "evidence_references", ["payload_hash"])

    op.create_table(
        "audit_events",
        sa.Column("audit_id", PK_BIGINT, autoincrement=True, nullable=False),
        sa.Column("incident_id", PK_BIGINT, nullable=True),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False, server_default="SUCCESS"),
        sa.Column("metadata_redacted", sa.JSON(), nullable=False),
        sa.Column("prev_hash", sa.String(length=64), nullable=True),
        sa.Column("event_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("audit_id"),
    )
    op.create_index("idx_audit_incident_time", "audit_events", ["incident_id", "created_at"])
    op.create_index("idx_audit_entity", "audit_events", ["entity_type", "entity_id"])
    op.create_index("idx_audit_event_type", "audit_events", ["event_type", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_table("evidence_references")
    op.drop_table("incidents")
    op.drop_table("services")
