from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..database.base import utc_now_naive
from ..models.incident import Incident
from ..repositories.incident_repo import IncidentRepository
from ..repositories.service_repo import ServiceRepository
from ..schemas.incident import IncidentCreateRequest, IncidentUpdateRequest
from .audit_service import AuditService

# Validated incident lifecycle transitions (aligned with docs/DATA_MODEL.md & API_SPECIFICATION.md)
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"INVESTIGATING", "ESCALATED", "CLOSED"},
    "INVESTIGATING": {"AWAITING_APPROVAL", "ESCALATED", "RESOLVED", "CLOSED"},
    "AWAITING_APPROVAL": {"REMEDIATING", "INVESTIGATING", "ESCALATED", "CLOSED"},
    "REMEDIATING": {"VERIFYING", "ESCALATED"},
    "VERIFYING": {"RESOLVED", "INVESTIGATING", "ESCALATED"},
    "RESOLVED": {"CLOSED", "INVESTIGATING"},
    "ESCALATED": {"INVESTIGATING", "CLOSED"},
    "CLOSED": {"INVESTIGATING"},
}


class IncidentService:
    """Manual/test incident lifecycle management with immutable audit logging."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = IncidentRepository(db)
        self.service_repo = ServiceRepository(db)
        self.audit = AuditService(db)

    def create_incident(self, req: IncidentCreateRequest, *, principal: Principal) -> Incident:
        if req.primary_service_id is not None and self.service_repo.get_by_id(req.primary_service_id) is None:
            raise AuraAppError("NOT_FOUND", f"Service {req.primary_service_id} not found.", status_code=404)

        incident_key = f"INC-{uuid.uuid4().hex[:12].upper()}"
        incident = Incident(
            incident_key=incident_key,
            title=redact_text(req.title, max_length=200),
            description=redact_text(req.description, max_length=2000) if req.description else None,
            severity=req.severity,
            status="OPEN",
            source=req.source,
            primary_service_id=req.primary_service_id,
            is_baseline_known=req.is_baseline_known,
            run_id=req.run_id,
            created_by=principal.subject,
        )
        created = self.repo.create(incident)
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="INCIDENT_OPENED",
            entity_type="incident",
            entity_id=str(created.incident_id),
            incident_id=created.incident_id,
            metadata={"incident_key": created.incident_key, "source": created.source, "severity": created.severity},
        )
        self.db.commit()
        return created

    def get_incident(self, incident_id: int) -> Incident:
        inc = self.repo.get_by_id(incident_id)
        if inc is None:
            raise AuraAppError("NOT_FOUND", f"Incident {incident_id} not found.", status_code=404)
        return inc

    def list_incidents(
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
        return self.repo.list_filtered(
            status=status,
            severity=severity,
            primary_service_id=primary_service_id,
            source=source,
            run_id=run_id,
            limit=limit,
            offset=offset,
        )

    def transition_status(
        self,
        incident_id: int,
        *,
        target_status: str,
        rationale: str,
        principal: Principal,
    ) -> Incident:
        inc = self.get_incident(incident_id)
        if target_status != inc.status:
            allowed = ALLOWED_TRANSITIONS.get(inc.status, set())
            if target_status not in allowed:
                raise AuraAppError(
                    "INVALID_STATE_TRANSITION",
                    f"Cannot transition incident from {inc.status} to {target_status}.",
                    status_code=409,
                    details={"current_status": inc.status, "allowed_targets": sorted(allowed)},
                )
            previous = inc.status
            inc.status = target_status
            if target_status == "RESOLVED":
                inc.resolved_at = utc_now_naive()
            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="INCIDENT_STATUS_CHANGED",
                entity_type="incident",
                entity_id=str(inc.incident_id),
                incident_id=inc.incident_id,
                metadata={"from": previous, "to": target_status, "rationale": redact_text(rationale, 500)},
            )
            self.db.commit()
        return inc

    def update_incident(self, incident_id: int, req: IncidentUpdateRequest, *, principal: Principal) -> Incident:
        inc = self.get_incident(incident_id)
        changed: dict[str, object] = {}
        if req.title is not None:
            inc.title = redact_text(req.title, 200)
            changed["title"] = inc.title
        if req.description is not None:
            inc.description = redact_text(req.description, 2000)
            changed["description_updated"] = True
        if req.severity is not None:
            inc.severity = req.severity
            changed["severity"] = req.severity
        if req.status is not None and req.status != inc.status:
            return self.transition_status(
                incident_id,
                target_status=req.status,
                rationale=req.rationale or "Updated via PATCH /incidents/{id}",
                principal=principal,
            )
        if changed:
            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="INCIDENT_UPDATED",
                entity_type="incident",
                entity_id=str(inc.incident_id),
                incident_id=inc.incident_id,
                metadata=changed,
            )
            self.db.commit()
        return inc
