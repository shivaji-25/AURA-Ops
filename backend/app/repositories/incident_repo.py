from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.incident import Incident


class IncidentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, incident: Incident) -> Incident:
        self.db.add(incident)
        self.db.flush()
        return incident

    def get_by_id(self, incident_id: int) -> Incident | None:
        return self.db.get(Incident, incident_id)

    def get_by_key(self, incident_key: str) -> Incident | None:
        return self.db.scalar(select(Incident).where(Incident.incident_key == incident_key))

    def list_filtered(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        primary_service_id: int | None = None,
        source: str | None = None,
        run_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        stmt = select(Incident)
        count_stmt = select(func.count(Incident.incident_id))

        filters = []
        if status is not None:
            filters.append(Incident.status == status)
        if severity is not None:
            filters.append(Incident.severity == severity)
        if primary_service_id is not None:
            filters.append(Incident.primary_service_id == primary_service_id)
        if source is not None:
            filters.append(Incident.source == source)
        if run_id is not None:
            filters.append(Incident.run_id == run_id)

        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(stmt.order_by(Incident.started_at.desc(), Incident.incident_id.desc()).limit(limit).offset(offset)).all()
        )
        return items, total
