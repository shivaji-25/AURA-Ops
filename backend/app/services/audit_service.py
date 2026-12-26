from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.redaction import redact_obj
from ..core.security import compute_event_hash
from ..models.audit import AuditEvent
from ..repositories.audit_repo import AuditRepository


_audit_thread_lock = threading.Lock()
_AUDIT_MYSQL_LOCK = "aura_ops_audit_chain"


class AuditService:
    """Append-only SHA-256 hash-chained audit logging service."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AuditRepository(db)

    def record(
        self,
        *,
        actor_id: str,
        actor_role: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        outcome: str = "SUCCESS",
        incident_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEvent:
        dialect = (self.db.bind.dialect.name if self.db.bind is not None else "").lower()
        is_mysql = "mysql" in dialect
        with _audit_thread_lock:
            if is_mysql:
                self.db.execute(text("SELECT GET_LOCK(:name, 5)"), {"name": _AUDIT_MYSQL_LOCK})
            try:
                latest = self.repo.get_latest_event()
                prev_hash = latest.event_hash if latest is not None else None
                clean_meta = redact_obj(metadata or {})

                canonical = {
                    "incident_id": incident_id,
                    "actor_id": actor_id,
                    "actor_role": actor_role,
                    "event_type": event_type,
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "outcome": outcome,
                    "metadata_redacted": clean_meta,
                }
                event_hash = compute_event_hash(prev_hash, canonical)

                event = AuditEvent(
                    incident_id=incident_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    event_type=event_type,
                    entity_type=entity_type,
                    entity_id=str(entity_id),
                    outcome=outcome,
                    metadata_redacted=clean_meta,
                    prev_hash=prev_hash,
                    event_hash=event_hash,
                )
                return self.repo.append(event)
            finally:
                if is_mysql:
                    try:
                        self.db.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": _AUDIT_MYSQL_LOCK})
                    except Exception:
                        pass

    def list_events(
        self,
        *,
        incident_id: int | None = None,
        event_type: str | None = None,
        actor_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        return self.repo.list_filtered(
            incident_id=incident_id,
            event_type=event_type,
            actor_id=actor_id,
            limit=limit,
            offset=offset,
        )

    def verify_chain(self) -> tuple[bool, int, int | None]:
        events = self.repo.list_all_ordered()
        expected_prev: str | None = None
        for ev in events:
            if ev.prev_hash != expected_prev:
                return False, len(events), ev.audit_id
            canonical = {
                "incident_id": ev.incident_id,
                "actor_id": ev.actor_id,
                "actor_role": ev.actor_role,
                "event_type": ev.event_type,
                "entity_type": ev.entity_type,
                "entity_id": ev.entity_id,
                "outcome": ev.outcome,
                "metadata_redacted": ev.metadata_redacted,
            }
            recomputed = compute_event_hash(ev.prev_hash, canonical)
            if recomputed != ev.event_hash:
                return False, len(events), ev.audit_id
            expected_prev = ev.event_hash
        return True, len(events), None
