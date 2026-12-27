from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.audit import AuditEvent


class AuditRepository:
    """Append-only repository (intentionally exposes ZERO update/delete methods)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_latest_event(self, *, for_share: bool = False) -> AuditEvent | None:
        stmt = select(AuditEvent).order_by(AuditEvent.audit_id.desc()).limit(1)
        if for_share:
            # Uses FOR SHARE (permitted with SELECT-only grant on aura_ops_app) to force
            # an InnoDB locking current read bypassing stale REPEATABLE-READ snapshots.
            stmt = stmt.with_for_update(read=True)
        return self.db.scalar(stmt)

    def append(self, event: AuditEvent) -> AuditEvent:
        self.db.add(event)
        self.db.flush()
        return event

    def list_all_ordered(self) -> list[AuditEvent]:
        return list(self.db.scalars(select(AuditEvent).order_by(AuditEvent.audit_id.asc())).all())

    def list_filtered(
        self,
        *,
        incident_id: int | None = None,
        event_type: str | None = None,
        actor_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        stmt = select(AuditEvent)
        count_stmt = select(func.count(AuditEvent.audit_id))

        filters = []
        if incident_id is not None:
            filters.append(AuditEvent.incident_id == incident_id)
        if event_type is not None:
            filters.append(AuditEvent.event_type == event_type)
        if actor_id is not None:
            filters.append(AuditEvent.actor_id == actor_id)

        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(stmt.order_by(AuditEvent.audit_id.desc()).limit(limit).offset(offset)).all()
        )
        return items, total
