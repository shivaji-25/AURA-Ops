from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import logging
from typing import Any, Protocol
import uuid

from sqlalchemy import desc, func, inspect as sa_inspect, or_
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from ..core.redaction import redact_text
from ..core.security import Role
from ..models.incident import Incident
from ..models.notification import IncidentNotification, NotificationDelivery
from .audit_service import AuditService

logger = logging.getLogger("aura_ops.notifications")


@dataclass(frozen=True)
class EmailDispatchResult:
    status: str  # ACCEPTED_TEST | FAILED | UNAVAILABLE
    provider_message_id: str | None = None
    error: str | None = None


class EmailTransport(Protocol):
    mode: str

    def send(
        self,
        *,
        notification_uid: str,
        recipient_role: str,
        subject: str,
        body_redacted: str,
    ) -> EmailDispatchResult: ...


class DisabledEmailTransport:
    """Default safe transport: NEVER sends external email."""

    mode = "disabled"

    def send(
        self,
        *,
        notification_uid: str,
        recipient_role: str,
        subject: str,
        body_redacted: str,
    ) -> EmailDispatchResult:
        return EmailDispatchResult(
            status="UNAVAILABLE",
            error="Email transport disabled (authorization and approved recipients required).",
        )


class LocalTestEmailTransport:
    """Isolated in-memory test transport (NEVER connects to SMTP or external networks)."""

    mode = "local_test"

    def __init__(self, *, fail_next_n: int = 0) -> None:
        self.sent: list[dict[str, Any]] = []
        self.fail_next_n = fail_next_n

    def send(
        self,
        *,
        notification_uid: str,
        recipient_role: str,
        subject: str,
        body_redacted: str,
    ) -> EmailDispatchResult:
        if self.fail_next_n > 0:
            self.fail_next_n -= 1
            return EmailDispatchResult(status="FAILED", error="Simulated local test transport failure.")
        msg_id = f"LOCAL-TEST-{uuid.uuid4().hex[:10].upper()}"
        self.sent.append(
            {
                "message_id": msg_id,
                "notification_uid": notification_uid,
                "recipient_role": recipient_role,
                "subject": redact_text(subject, 200),
                "body_redacted": redact_text(body_redacted, 1000),
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return EmailDispatchResult(status="ACCEPTED_TEST", provider_message_id=msg_id)


def _is_missing_table_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "no such table" in msg or "doesn't exist" in msg or "1146" in msg


def compute_notification_dedup_key(
    *,
    incident_id: int | None,
    service_name: str,
    event_type: str,
    channel: str,
    severity: str,
) -> str:
    raw = f"{incident_id or 'none'}|{service_name}|{event_type}|{channel}|{severity}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NotificationService:
    """Centralized, deduplicated notification engine with bounded retry & critical escalation."""

    def __init__(
        self,
        db: Session,
        *,
        email_transport: EmailTransport | None = None,
        max_retries: int = 3,
        escalation_minutes: int = 15,
    ) -> None:
        self.db = db
        self.email_transport: EmailTransport = email_transport or DisabledEmailTransport()
        self.max_retries = max_retries
        self.escalation_minutes = escalation_minutes
        self.audit = AuditService(db)

    def _storage_available(self) -> bool:
        try:
            conn = self.db.connection()
            return bool(sa_inspect(conn).has_table("incident_notifications"))
        except (OperationalError, ProgrammingError) as exc:
            if _is_missing_table_error(exc):
                return False
            raise

    def emit_alert(
        self,
        *,
        incident_id: int | None,
        service_name: str,
        event_type: str,
        severity: str,
        title: str,
        summary: str,
        impact_summary: str | None = None,
        suspected_cause: str | None = None,
        recommended_action: str | None = None,
        recovery_risk: str | None = None,
        approval_required: bool = False,
        approval_id: int | None = None,
        evidence_refs: list[str] | None = None,
        destination_role: str = "ADMIN",
        first_observed_at: datetime | None = None,
        actor_id: str = "aura-ops-notifier",
        actor_role: str = Role.SYSTEM_AGENT.value,
        send_email_if_major: bool = True,
        commit: bool = True,
    ) -> dict[str, Any]:
        """Persist an immediate IN_APP alert (deduplicated) + optional disabled/local_test email record."""
        if not self._storage_available():
            return {
                "created": False,
                "storage_mode": "MIGRATION_PENDING",
                "reason": "incident_notifications table missing (run approved migration 0009).",
                "notification": None,
            }

        now = _utc_naive()
        dedup_in_app = compute_notification_dedup_key(
            incident_id=incident_id,
            service_name=service_name,
            event_type=event_type,
            channel="IN_APP",
            severity=severity,
        )
        existing = (
            self.db.query(IncidentNotification)
            .filter(IncidentNotification.dedup_key == dedup_in_app)
            .first()
        )
        if existing is not None:
            # Update enriched diagnosis/recommendation without duplicating the alert!
            updated = False
            if suspected_cause and existing.suspected_cause != suspected_cause[:200]:
                existing.suspected_cause = redact_text(suspected_cause, 200)
                updated = True
            if recommended_action and existing.recommended_action != recommended_action[:120]:
                existing.recommended_action = redact_text(recommended_action, 120)
                updated = True
            if recovery_risk and existing.recovery_risk != recovery_risk[:16]:
                existing.recovery_risk = recovery_risk[:16]
                updated = True
            if approval_required and not existing.approval_required:
                existing.approval_required = True
                updated = True
            if approval_id is not None and existing.approval_id is None:
                existing.approval_id = approval_id
                updated = True
            if updated:
                existing.updated_at = now
                if commit:
                    self.db.commit()
                    self.db.refresh(existing)
            return {
                "created": False,
                "deduplicated": True,
                "storage_mode": "MYSQL_OR_SQLITE",
                "notification": self.serialize(existing),
            }

        notif = IncidentNotification(
            notification_uid=f"NTF-{uuid.uuid4().hex[:12].upper()}",
            incident_id=incident_id,
            service_name=service_name[:64],
            event_type=event_type[:48],
            severity=severity[:16],
            title=redact_text(title, 200),
            summary_redacted=redact_text(summary, 2000),
            impact_summary=redact_text(impact_summary, 300) if impact_summary else None,
            suspected_cause=redact_text(suspected_cause, 200) if suspected_cause else None,
            recommended_action=redact_text(recommended_action, 120) if recommended_action else None,
            recovery_risk=recovery_risk[:16] if recovery_risk else None,
            approval_required=approval_required,
            approval_id=approval_id,
            evidence_refs_json=list(evidence_refs or [])[:20],
            destination_role=destination_role[:32],
            channel="IN_APP",
            delivery_status="DELIVERED",
            attempts=1,
            max_attempts=self.max_retries,
            first_observed_at=(
                first_observed_at.astimezone(timezone.utc).replace(tzinfo=None)
                if (first_observed_at is not None and first_observed_at.tzinfo is not None)
                else (first_observed_at or now)
            ),
            dedup_key=dedup_in_app,
            created_at=now,
            updated_at=now,
        )
        try:
            self.db.add(notif)
            self.db.flush()
            self.db.add(
                NotificationDelivery(
                    notification_id=notif.notification_id,
                    channel="IN_APP",
                    attempt_no=1,
                    status="DELIVERED",
                    attempted_at=now,
                )
            )
            self.audit.record(
                actor_id=actor_id,
                actor_role=actor_role,
                event_type="NOTIFICATION_CREATED",
                entity_type="notification",
                entity_id=notif.notification_uid,
                outcome="DELIVERED",
                incident_id=incident_id,
                metadata={
                    "service": service_name,
                    "event_type": event_type,
                    "severity": severity,
                    "channel": "IN_APP",
                },
            )

            email_result: EmailDispatchResult | None = None
            if send_email_if_major and severity in ("HIGH", "CRITICAL"):
                email_result = self._attempt_email_delivery(notif, now=now)

            if commit:
                self.db.commit()
                self.db.refresh(notif)
            return {
                "created": True,
                "deduplicated": False,
                "storage_mode": "MYSQL_OR_SQLITE",
                "email_mode": self.email_transport.mode,
                "email_status": email_result.status if email_result else "SKIPPED",
                "notification": self.serialize(notif),
            }
        except IntegrityError:
            self.db.rollback()
            existing = (
                self.db.query(IncidentNotification)
                .filter(IncidentNotification.dedup_key == dedup_in_app)
                .first()
            )
            return {
                "created": False,
                "deduplicated": True,
                "storage_mode": "MYSQL_OR_SQLITE",
                "notification": self.serialize(existing) if existing else None,
            }

    def _attempt_email_delivery(self, notif: IncidentNotification, *, now: datetime) -> EmailDispatchResult:
        res = self.email_transport.send(
            notification_uid=notif.notification_uid,
            recipient_role=notif.destination_role,
            subject=f"[AURA-Ops {notif.severity}] {notif.title}",
            body_redacted=notif.summary_redacted,
        )
        attempt_no = (
            self.db.query(func.count(NotificationDelivery.delivery_id))
            .filter(
                NotificationDelivery.notification_id == notif.notification_id,
                NotificationDelivery.channel == "EMAIL",
            )
            .scalar()
            or 0
        ) + 1
        self.db.add(
            NotificationDelivery(
                notification_id=notif.notification_id,
                channel="EMAIL",
                attempt_no=int(attempt_no),
                status=res.status,
                provider_message_id=res.provider_message_id,
                error_redacted=redact_text(res.error, 255) if res.error else None,
                attempted_at=now,
            )
        )
        if res.status == "FAILED" and attempt_no < notif.max_attempts:
            backoff_sec = min(300, 30 * (2 ** (attempt_no - 1)))
            notif.last_error = redact_text(res.error, 255) if res.error else "Email delivery failed."
            notif.next_retry_at = now + timedelta(seconds=backoff_sec)
            notif.attempts = max(notif.attempts, int(attempt_no))
        elif res.status == "FAILED":
            notif.last_error = redact_text(res.error, 255) if res.error else "Max email retries exhausted."
            notif.next_retry_at = None
            notif.attempts = max(notif.attempts, int(attempt_no))
        elif res.status == "ACCEPTED_TEST":
            notif.last_error = None
            notif.next_retry_at = None
            notif.attempts = max(notif.attempts, int(attempt_no))
        elif res.status == "UNAVAILABLE":
            notif.last_error = redact_text(res.error, 255) if res.error else "Email channel unavailable."
            notif.next_retry_at = None
        # Keep IN_APP status DELIVERED so dashboard operator ALWAYS sees the alert!
        notif.updated_at = now
        return res

    def retry_pending_deliveries(self, *, now_utc: datetime | None = None) -> dict[str, Any]:
        if not self._storage_available():
            return {"storage_mode": "MIGRATION_PENDING", "retried": 0, "accepted": 0, "failed": 0, "exhausted": 0}
        now = (
            now_utc.astimezone(timezone.utc).replace(tzinfo=None)
            if (now_utc is not None and now_utc.tzinfo is not None)
            else (now_utc or _utc_naive())
        )
        candidates = (
            self.db.query(IncidentNotification)
            .filter(
                IncidentNotification.next_retry_at.isnot(None),
                IncidentNotification.next_retry_at <= now,
            )
            .limit(50)
            .all()
        )
        accepted = failed = exhausted = 0
        for notif in candidates:
            res = self._attempt_email_delivery(notif, now=now)
            if res.status == "ACCEPTED_TEST":
                accepted += 1
            elif notif.next_retry_at is None:
                exhausted += 1
            else:
                failed += 1
        self.db.commit()
        return {
            "storage_mode": "MYSQL_OR_SQLITE",
            "retried": len(candidates),
            "accepted": accepted,
            "failed": failed,
            "exhausted": exhausted,
        }

    def acknowledge(self, notification_id: int, *, actor_id: str, actor_role: str) -> dict[str, Any] | None:
        if not self._storage_available():
            return None
        notif = (
            self.db.query(IncidentNotification)
            .filter(IncidentNotification.notification_id == notification_id)
            .first()
        )
        if notif is None:
            return None
        if notif.acknowledged_at is None:
            now = _utc_naive()
            notif.acknowledged_by = actor_id[:64]
            notif.acknowledged_at = now
            notif.updated_at = now
            self.audit.record(
                actor_id=actor_id,
                actor_role=actor_role,
                event_type="NOTIFICATION_ACKNOWLEDGED",
                entity_type="notification",
                entity_id=notif.notification_uid,
                outcome="ACKNOWLEDGED",
                incident_id=notif.incident_id,
                metadata={"note": "Acknowledgment does not approve recovery or close the incident."},
            )
            self.db.commit()
            self.db.refresh(notif)
        return self.serialize(notif)

    def escalate_unacknowledged_critical(self, *, now_utc: datetime | None = None) -> dict[str, Any]:
        if not self._storage_available():
            return {"storage_mode": "MIGRATION_PENDING", "escalated_count": 0, "escalated_ids": []}
        now = (
            now_utc.astimezone(timezone.utc).replace(tzinfo=None)
            if (now_utc is not None and now_utc.tzinfo is not None)
            else (now_utc or _utc_naive())
        )
        cutoff = now - timedelta(minutes=self.escalation_minutes)
        stale_crit = (
            self.db.query(IncidentNotification)
            .filter(
                IncidentNotification.severity == "CRITICAL",
                IncidentNotification.acknowledged_at.is_(None),
                IncidentNotification.escalated_at.is_(None),
                IncidentNotification.event_type != "UNACK_ESCALATED",
                IncidentNotification.created_at <= cutoff,
            )
            .limit(50)
            .all()
        )
        escalated_ids: list[int] = []
        for orig in stale_crit:
            orig.escalated_at = now
            orig.updated_at = now
            self.emit_alert(
                incident_id=orig.incident_id,
                service_name=orig.service_name,
                event_type="UNACK_ESCALATED",
                severity="CRITICAL",
                title=f"ESCALATED (unacknowledged >{self.escalation_minutes}m): {orig.title}"[:200],
                summary=f"Original alert {orig.notification_uid} remains unacknowledged past SLA ({self.escalation_minutes} min). Escalated to ADMIN.",
                impact_summary=orig.impact_summary,
                suspected_cause=orig.suspected_cause,
                recommended_action=orig.recommended_action or "ESCALATE_TO_OPERATOR",
                recovery_risk=orig.recovery_risk or "HIGH",
                approval_required=orig.approval_required,
                approval_id=orig.approval_id,
                destination_role="ADMIN",
                first_observed_at=orig.first_observed_at,
                commit=False,
            )
            escalated_ids.append(orig.notification_id)
        if escalated_ids:
            self.db.commit()
        return {
            "storage_mode": "MYSQL_OR_SQLITE",
            "escalated_count": len(escalated_ids),
            "escalated_ids": escalated_ids,
        }

    def list_notifications(
        self,
        *,
        unread_only: bool = False,
        severity: str | None = None,
        incident_id: int | None = None,
        event_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        if not self._storage_available():
            return {
                "storage_mode": "MIGRATION_PENDING",
                "email_mode": self.email_transport.mode,
                "total": 0,
                "items": [],
            }
        q = self.db.query(IncidentNotification)
        if unread_only:
            q = q.filter(IncidentNotification.acknowledged_at.is_(None))
        if severity:
            q = q.filter(IncidentNotification.severity == severity.upper())
        if incident_id is not None:
            q = q.filter(IncidentNotification.incident_id == incident_id)
        if event_type:
            q = q.filter(IncidentNotification.event_type == event_type.upper())
        total = int(q.count())
        rows = q.order_by(desc(IncidentNotification.created_at), desc(IncidentNotification.notification_id)).offset(offset).limit(limit).all()
        return {
            "storage_mode": "MYSQL_OR_SQLITE",
            "email_mode": self.email_transport.mode,
            "total": total,
            "items": [self.serialize(r) for r in rows],
        }

    def summary(self, *, pending_approvals_count: int = 0) -> dict[str, Any]:
        if not self._storage_available():
            return {
                "storage_mode": "MIGRATION_PENDING",
                "email_mode": self.email_transport.mode,
                "total": 0,
                "unread_count": 0,
                "critical_unread": 0,
                "high_unread": 0,
                "escalated_count": 0,
                "pending_retries": 0,
                "pending_approvals": pending_approvals_count,
                "latest_alerts": [],
            }
        total = int(self.db.query(func.count(IncidentNotification.notification_id)).scalar() or 0)
        unread = int(
            self.db.query(func.count(IncidentNotification.notification_id))
            .filter(IncidentNotification.acknowledged_at.is_(None))
            .scalar()
            or 0
        )
        crit_unread = int(
            self.db.query(func.count(IncidentNotification.notification_id))
            .filter(IncidentNotification.acknowledged_at.is_(None), IncidentNotification.severity == "CRITICAL")
            .scalar()
            or 0
        )
        high_unread = int(
            self.db.query(func.count(IncidentNotification.notification_id))
            .filter(IncidentNotification.acknowledged_at.is_(None), IncidentNotification.severity == "HIGH")
            .scalar()
            or 0
        )
        escalated = int(
            self.db.query(func.count(IncidentNotification.notification_id))
            .filter(or_(IncidentNotification.escalated_at.isnot(None), IncidentNotification.event_type == "UNACK_ESCALATED"))
            .scalar()
            or 0
        )
        pending_retries = int(
            self.db.query(func.count(IncidentNotification.notification_id))
            .filter(IncidentNotification.next_retry_at.isnot(None))
            .scalar()
            or 0
        )
        latest = (
            self.db.query(IncidentNotification)
            .order_by(desc(IncidentNotification.created_at), desc(IncidentNotification.notification_id))
            .limit(8)
            .all()
        )
        return {
            "storage_mode": "MYSQL_OR_SQLITE",
            "email_mode": self.email_transport.mode,
            "total": total,
            "unread_count": unread,
            "critical_unread": crit_unread,
            "high_unread": high_unread,
            "escalated_count": escalated,
            "pending_retries": pending_retries,
            "pending_approvals": pending_approvals_count,
            "latest_alerts": [self.serialize(r) for r in latest],
        }

    def serialize(self, row: IncidentNotification) -> dict[str, Any]:
        delivs = (
            self.db.query(NotificationDelivery)
            .filter(NotificationDelivery.notification_id == row.notification_id)
            .order_by(desc(NotificationDelivery.attempted_at), desc(NotificationDelivery.delivery_id))
            .limit(10)
            .all()
        )
        return {
            "notification_id": row.notification_id,
            "notification_uid": row.notification_uid,
            "incident_id": row.incident_id,
            "service_name": row.service_name,
            "event_type": row.event_type,
            "severity": row.severity,
            "title": row.title,
            "summary_redacted": row.summary_redacted,
            "impact_summary": row.impact_summary,
            "suspected_cause": row.suspected_cause,
            "recommended_action": row.recommended_action,
            "recovery_risk": row.recovery_risk,
            "approval_required": bool(row.approval_required),
            "approval_id": row.approval_id,
            "evidence_refs": list(row.evidence_refs_json or []),
            "destination_role": row.destination_role,
            "channel": row.channel,
            "delivery_status": row.delivery_status,
            "attempts": row.attempts,
            "max_attempts": row.max_attempts,
            "last_error": row.last_error,
            "next_retry_at": row.next_retry_at.replace(tzinfo=timezone.utc).isoformat() if row.next_retry_at else None,
            "acknowledged_by": row.acknowledged_by,
            "acknowledged_at": row.acknowledged_at.replace(tzinfo=timezone.utc).isoformat() if row.acknowledged_at else None,
            "escalated_at": row.escalated_at.replace(tzinfo=timezone.utc).isoformat() if row.escalated_at else None,
            "first_observed_at": row.first_observed_at.replace(tzinfo=timezone.utc).isoformat() if row.first_observed_at else None,
            "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat() if row.created_at else None,
            "deliveries": [
                {
                    "delivery_id": d.delivery_id,
                    "channel": d.channel,
                    "attempt_no": d.attempt_no,
                    "status": d.status,
                    "provider_message_id": d.provider_message_id,
                    "error_redacted": d.error_redacted,
                    "attempted_at": d.attempted_at.replace(tzinfo=timezone.utc).isoformat() if d.attempted_at else None,
                }
                for d in delivs
            ],
        }
