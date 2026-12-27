from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.redaction import redact_obj
from ..core.security import compute_event_hash
from ..database.connection import AUDIT_MYSQL_LOCK_NAME
from ..models.audit import AuditEvent
from ..repositories.audit_repo import AuditRepository


_audit_thread_lock = threading.Lock()
_AUDIT_MYSQL_LOCK = AUDIT_MYSQL_LOCK_NAME


class AuditService:
    """Append-only SHA-256 hash-chained audit logging service."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AuditRepository(db)

    def _acquire_mysql_chain_lock(self) -> None:
        """Hold MySQL advisory lock for the entire transaction until pool checkin after commit/rollback."""
        conn = self.db.connection()
        raw_conn = getattr(conn, "connection", None)
        rec = getattr(raw_conn, "_connection_record", None) or getattr(conn, "_connection_record", None)
        if rec is None:
            # Fallback when session is bound directly to a raw Connection
            if conn.info.get("aura_audit_lock_held"):
                return
            acquired = conn.execute(text("SELECT GET_LOCK(:name, 10)"), {"name": _AUDIT_MYSQL_LOCK}).scalar()
            if acquired != 1:
                raise RuntimeError("Could not acquire MySQL audit chain lock within timeout.")
            conn.info["aura_audit_lock_held"] = True
            return
        if rec.info.get("aura_audit_lock_held"):
            return
        acquired = conn.execute(text("SELECT GET_LOCK(:name, 10)"), {"name": _AUDIT_MYSQL_LOCK}).scalar()
        if acquired != 1:
            raise RuntimeError("Could not acquire MySQL audit chain lock within timeout.")
        rec.info["aura_audit_lock_held"] = True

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

        def _append() -> AuditEvent:
            latest = self.repo.get_latest_event(for_share=is_mysql)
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

        if is_mysql:
            # Never hold _audit_thread_lock across transactions (deadlock risk); MySQL
            # GET_LOCK serializes across both threads and processes and releases on pool checkin
            # after the caller's commit()/rollback()/close().
            self._acquire_mysql_chain_lock()
            return _append()

        with _audit_thread_lock:
            return _append()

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
        detail = self.verify_chain_detailed()
        return detail["intact"], detail["checked_count"], detail["first_broken_id"]

    def verify_chain_detailed(self) -> dict[str, Any]:
        """Full read-only SHA-256 verification keeping historical forks distinct from recent rows."""
        events = self.repo.list_all_ordered()
        expected_prev: str | None = None
        fork_ids: list[int] = []
        first_broken: int | None = None
        last_break_id: int | None = None
        hash_corruptions = 0

        for ev in events:
            prev_bad = ev.prev_hash != expected_prev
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
            hash_bad = recomputed != ev.event_hash
            if prev_bad:
                fork_ids.append(int(ev.audit_id))
            if hash_bad:
                hash_corruptions += 1
            if prev_bad or hash_bad:
                if first_broken is None:
                    first_broken = int(ev.audit_id)
                last_break_id = int(ev.audit_id)
            expected_prev = ev.event_hash

        total = len(events)
        last_fork = last_break_id
        recent_count = sum(1 for ev in events if last_fork is not None and int(ev.audit_id) > last_fork) if last_fork is not None else total
        recent_intact = True
        if last_fork is not None:
            # Verify every row strictly after last_fork links cleanly and hashes cleanly.
            tail_prev: str | None = None
            for ev in events:
                if int(ev.audit_id) == last_fork:
                    tail_prev = ev.event_hash
                    continue
                if int(ev.audit_id) > last_fork:
                    if ev.prev_hash != tail_prev:
                        recent_intact = False
                        break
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
                    if compute_event_hash(ev.prev_hash, canonical) != ev.event_hash:
                        recent_intact = False
                        break
                    tail_prev = ev.event_hash

        return {
            "intact": len(fork_ids) == 0 and hash_corruptions == 0,
            "checked_count": total,
            "first_broken_id": first_broken,
            "historical_fork_count": len(fork_ids),
            "historical_fork_ids": fork_ids[:50],
            "hash_corruption_count": hash_corruptions,
            "last_fork_audit_id": last_fork,
            "recent_chain_intact_since_last_fork": recent_intact,
            "recent_verified_count": recent_count,
        }
