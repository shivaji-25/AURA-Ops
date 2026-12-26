from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..models.evidence import EvidenceReference
from ..normalization import compute_payload_hash, to_utc
from ..repositories.evidence_repo import EvidenceRepository
from ..repositories.incident_repo import IncidentRepository
from ..repositories.service_repo import ServiceRepository
from ..schemas.evidence import EvidenceCreateRequest
from .audit_service import AuditService


class EvidenceService:
    """Deduplicated, redacted evidence reference management (no RCA ranking in Phase 4)."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = EvidenceRepository(db)
        self.incident_repo = IncidentRepository(db)
        self.service_repo = ServiceRepository(db)
        self.audit = AuditService(db)

    def register_evidence(self, req: EvidenceCreateRequest, *, principal: Principal) -> tuple[EvidenceReference, bool]:
        if req.incident_id is not None and self.incident_repo.get_by_id(req.incident_id) is None:
            raise AuraAppError("NOT_FOUND", f"Incident {req.incident_id} not found.", status_code=404)

        service_id: int | None = None
        if req.service_name is not None:
            svc = self.service_repo.get_by_name(req.service_name)
            if svc is None:
                raise AuraAppError("NOT_FOUND", f"Service '{req.service_name}' not found.", status_code=404)
            service_id = svc.service_id

        observed_utc = to_utc(req.observed_at or datetime.now(timezone.utc)).replace(tzinfo=None)
        summary_redacted = redact_text(req.summary, max_length=1000)
        payload_hash = compute_payload_hash(
            {
                "incident_id": req.incident_id,
                "service_id": service_id,
                "source_type": req.source_type,
                "external_system": req.external_system,
                "external_ref": req.external_ref,
                "metric_name": req.metric_name,
                "metric_value": str(req.metric_value) if req.metric_value is not None else None,
                "trace_id": req.trace_id,
                "summary": summary_redacted,
                "observed_at": observed_utc.isoformat(),
            }
        )

        duplicate = self.repo.find_duplicate(incident_id=req.incident_id, payload_hash=payload_hash)
        if duplicate is not None:
            return duplicate, False

        evidence = EvidenceReference(
            incident_id=req.incident_id,
            service_id=service_id,
            source_type=req.source_type,
            stance=req.stance,
            external_system=req.external_system,
            external_ref=req.external_ref,
            payload_hash=payload_hash,
            summary_redacted=summary_redacted,
            metric_name=req.metric_name,
            metric_value=req.metric_value,
            unit=req.unit,
            severity=req.severity,
            trace_id=req.trace_id,
            span_id=req.span_id,
            correlation_id=req.correlation_id or req.trace_id,
            data_quality_status=req.data_quality_status,
            is_available=req.is_available,
            observed_at=observed_utc,
        )
        created = self.repo.create(evidence)
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="EVIDENCE_REGISTERED",
            entity_type="evidence_reference",
            entity_id=str(created.evidence_id),
            incident_id=req.incident_id,
            metadata={
                "source_type": created.source_type,
                "external_system": created.external_system,
                "data_quality_status": created.data_quality_status,
            },
        )
        self.db.commit()
        return created, True

    def get_evidence(self, evidence_id: int) -> EvidenceReference:
        ev = self.repo.get_by_id(evidence_id)
        if ev is None:
            raise AuraAppError("NOT_FOUND", f"Evidence {evidence_id} not found.", status_code=404)
        return ev

    def list_evidence(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        stance: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EvidenceReference], int]:
        return self.repo.list_filtered(
            incident_id=incident_id,
            service_id=service_id,
            source_type=source_type,
            stance=stance,
            from_utc=from_utc.replace(tzinfo=None) if from_utc else None,
            to_utc=to_utc.replace(tzinfo=None) if to_utc else None,
            limit=limit,
            offset=offset,
        )
