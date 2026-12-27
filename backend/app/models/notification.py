from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class IncidentNotification(Base):
    """Persistent, deduplicated in-app & multi-channel operational incident alert."""

    __tablename__ = "incident_notifications"
    __table_args__ = (
        UniqueConstraint("dedup_key", name="uk_inc_notif_dedup"),
        Index("idx_inc_notif_unread_sev", "acknowledged_at", "severity", "created_at"),
        Index("idx_inc_notif_incident", "incident_id", "created_at"),
        Index("idx_inc_notif_delivery", "delivery_status", "next_retry_at"),
    )

    notification_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    notification_uid: Mapped[str] = mapped_column(String(48), nullable=False, unique=True)
    incident_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="SET NULL"),
        nullable=True,
    )
    service_name: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    # INCIDENT_DETECTED | SEVERITY_ESCALATED | APPROVAL_REQUIRED | RECOVERY_FAILED | RECOVERY_VERIFIED | BEHAVIORAL_ALERT | UNACK_ESCALATED
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="HIGH")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    impact_summary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    suspected_cause: Mapped[str | None] = mapped_column(String(200), nullable=True)
    recommended_action: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recovery_risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
    evidence_refs_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    destination_role: Mapped[str] = mapped_column(String(32), nullable=False, default="ADMIN")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="IN_APP")
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="DELIVERED")
    # PENDING | DELIVERED | ACCEPTED_TEST | FAILED | UNAVAILABLE
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    first_observed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    updated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME,
        nullable=False,
        default=utc_now_naive,
        onupdate=utc_now_naive,
    )

    deliveries = relationship(
        "NotificationDelivery",
        back_populates="notification",
        cascade="all, delete-orphan",
    )


class NotificationDelivery(Base):
    """Per-attempt audit record for external/optional notification transport deliveries."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        Index("idx_notif_deliv_notif_time", "notification_id", "attempted_at"),
    )

    delivery_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    notification_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("incident_notifications.notification_id", ondelete="CASCADE"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # ACCEPTED_TEST | DELIVERED | FAILED | UNAVAILABLE
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_redacted: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    notification = relationship("IncidentNotification", back_populates="deliveries")
