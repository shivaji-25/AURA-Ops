from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse

from ...core.security import Principal, Role
from ...models.remediation import RecoveryApproval
from ...schemas.common import PaginatedResponse
from ...schemas.responses import (
    EvidenceDetailsResponse,
    EvidenceRecoveryVerificationResponse,
    EvidenceSummaryResponse,
    EvidenceTimelineResponse,
    TraceCorrelationResponse,
)
from ...schemas.evidence import EvidenceCreateRequest, EvidenceDto
from ...services import EvidenceService, TelemetryService
from ..deps import get_evidence_service, get_telemetry_service, require_operator, require_viewer

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/summary", response_model=EvidenceSummaryResponse, summary="Full-dataset evidence KPIs and chart distributions")
def evidence_summary(
    incident_id: int | None = Query(default=None),
    service_id: int | None = Query(default=None),
    source_type: str | None = Query(default=None),
    external_system: str | None = Query(default=None),
    stance: str | None = Query(default=None),
    data_quality_status: str | None = Query(default=None),
    is_available: bool | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude evidence from MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    principal: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> dict[str, Any]:
    return svc.get_summary(
        incident_id=incident_id,
        service_id=service_id,
        source_type=source_type,
        external_system=external_system,
        stance=stance,
        data_quality_status=data_quality_status,
        is_available=is_available,
        trace_id=trace_id,
        q=q,
        from_utc=from_utc,
        to_utc=to_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
    )


@router.get("/timeline", response_model=EvidenceTimelineResponse, summary="Unified chronological investigation timeline across modalities")
def evidence_timeline(
    incident_id: int | None = Query(default=None),
    limit: int = Query(default=60, ge=5, le=200),
    _: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> dict[str, Any]:
    events = svc.get_unified_timeline(incident_id=incident_id, limit=limit)
    return {"incident_id": incident_id, "count": len(events), "events": events}


@router.get("/recovery-verification", response_model=EvidenceRecoveryVerificationResponse, summary="Simulated recovery verification evidence (SIMULATION_ONLY)")
def evidence_recovery_verification(
    incident_id: int | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    _: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> dict[str, Any]:
    items = svc.list_recovery_evidence(incident_id=incident_id, limit=limit)
    return {"mode": "SIMULATION_ONLY", "count": len(items), "items": items}


@router.get("/correlate/trace/{trace_id}", response_model=TraceCorrelationResponse, summary="Correlate DB evidence, Tempo span tree, and Loki logs by trace_id")
def correlate_evidence_by_trace(
    trace_id: str,
    _: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> dict[str, Any]:
    return svc.correlate_by_trace(trace_id, loki=telemetry.loki, tempo=telemetry.tempo)


@router.get("/export", response_class=PlainTextResponse, summary="Export filtered evidence references as formula-safe CSV")
def export_evidence(
    incident_id: int | None = Query(default=None),
    service_id: int | None = Query(default=None),
    source_type: str | None = Query(default=None),
    external_system: str | None = Query(default=None),
    stance: str | None = Query(default=None),
    data_quality_status: str | None = Query(default=None),
    is_available: bool | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude evidence from MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    principal: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> PlainTextResponse:
    csv_text = svc.export_csv(
        incident_id=incident_id,
        service_id=service_id,
        source_type=source_type,
        external_system=external_system,
        stance=stance,
        data_quality_status=data_quality_status,
        is_available=is_available,
        trace_id=trace_id,
        q=q,
        from_utc=from_utc,
        to_utc=to_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
    )
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="aura-ops-evidence.csv"'},
    )


@router.post("", response_model=EvidenceDto, status_code=status.HTTP_201_CREATED, summary="Register redacted evidence reference")
def register_evidence(
    req: EvidenceCreateRequest,
    response: Response,
    principal: Principal = Depends(require_operator),
    svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    item, created = svc.register_evidence(req, principal=principal)
    if not created:
        response.status_code = status.HTTP_200_OK
    return svc.enrich_dto(item)


@router.get("", response_model=PaginatedResponse[EvidenceDto], summary="List redacted evidence references")
def list_evidence(
    incident_id: int | None = Query(default=None),
    service_id: int | None = Query(default=None),
    source_type: str | None = Query(default=None),
    external_system: str | None = Query(default=None),
    stance: str | None = Query(default=None),
    data_quality_status: str | None = Query(default=None),
    is_available: bool | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude evidence from MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    sort_by: str = Query(default="observed_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> PaginatedResponse[EvidenceDto]:
    items, total = svc.list_evidence(
        incident_id=incident_id,
        service_id=service_id,
        source_type=source_type,
        external_system=external_system,
        stance=stance,
        data_quality_status=data_quality_status,
        is_available=is_available,
        trace_id=trace_id,
        q=q,
        from_utc=from_utc,
        to_utc=to_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    svc_names = svc.repo.service_names_map()
    return PaginatedResponse(
        items=[svc.enrich_dto(i, svc_names) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{evidence_id}/details", response_model=EvidenceDetailsResponse, summary="Evidence detail bundle with Grafana links and trace-correlated siblings")
def get_evidence_details(
    evidence_id: int,
    principal: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> dict[str, Any]:
    if principal.role == Role.APPROVER:
        ev = svc.get_evidence(evidence_id)
        linked = (
            svc.db.query(RecoveryApproval.approval_id)
            .filter(RecoveryApproval.incident_id == ev.incident_id)
            .first()
            if ev.incident_id is not None
            else None
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Evidence {evidence_id} not found.")
    return svc.get_detail_bundle(evidence_id)


@router.get("/{evidence_id}", response_model=EvidenceDto, summary="Get single evidence reference")
def get_evidence(
    evidence_id: int,
    principal: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    ev = svc.get_evidence(evidence_id)
    if principal.role == Role.APPROVER:
        linked = (
            svc.db.query(RecoveryApproval.approval_id)
            .filter(RecoveryApproval.incident_id == ev.incident_id)
            .first()
            if ev.incident_id is not None
            else None
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Evidence {evidence_id} not found.")
    return svc.enrich_dto(ev)
