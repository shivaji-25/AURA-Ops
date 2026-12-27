from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse

from ...core.security import Principal, Role
from ...models.remediation import RecoveryApproval
from ...schemas.common import PaginatedResponse
from ...schemas.responses import (
    IncidentDetailsResponse,
    IncidentListResponse,
    IncidentsSummaryResponse,
    IncidentTelemetryResponse,
    IncidentTimelineResponse,
)
from ...schemas.evidence import EvidenceCreateRequest, EvidenceDto
from ...schemas.incident import (
    IncidentCreateRequest,
    IncidentDto,
    IncidentStatusUpdateRequest,
    IncidentUpdateRequest,
)
from ...services import EvidenceService, IncidentService, TelemetryService
from ..deps import get_evidence_service, get_incident_service, get_telemetry_service, require_operator, require_viewer

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _ensure_incident_scope(svc: IncidentService, principal: Principal, incident_id: int):
    inc = svc.get_incident(incident_id)
    if principal.role == Role.APPROVER:
        linked = (
            svc.db.query(RecoveryApproval.approval_id)
            .filter(RecoveryApproval.incident_id == incident_id)
            .first()
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    elif principal.role == Role.ADMIN and inc.severity != "CRITICAL":
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return inc


@router.get("/summary", response_model=IncidentsSummaryResponse, summary="Full-dataset incident KPI summary and chart distributions")
def get_incidents_summary(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    primary_service_id: int | None = Query(default=None),
    source: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude MANUAL_TEST, SIMULATED, FIXTURE, and integration-test artifacts."),
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> dict[str, Any]:
    return svc.get_summary(
        status=status_filter,
        severity=severity,
        primary_service_id=primary_service_id,
        source=source,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
        critical_only=principal.role == Role.ADMIN,
    )


@router.get("/export", response_class=PlainTextResponse, summary="Export filtered incidents as CSV (formula-injection safe)")
def export_incidents_csv(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    primary_service_id: int | None = Query(default=None),
    source: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude MANUAL_TEST, SIMULATED, FIXTURE, and integration-test artifacts."),
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> PlainTextResponse:
    csv_text = svc.export_csv(
        status=status_filter,
        severity=severity,
        primary_service_id=primary_service_id,
        source=source,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
        critical_only=principal.role == Role.ADMIN,
    )
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="aura-ops-incidents.csv"'},
    )


@router.post("", response_model=IncidentDto, status_code=status.HTTP_201_CREATED, summary="Create manual or test incident")
def create_incident(
    req: IncidentCreateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(svc.create_incident(req, principal=principal))


@router.get("", response_model=IncidentListResponse, summary="List incidents with filtering, search, sorting & pagination")
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    primary_service_id: int | None = Query(default=None),
    source: str | None = Query(default=None),
    run_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude MANUAL_TEST, SIMULATED, FIXTURE, and integration-test artifacts."),
    sort_by: str = Query(default="started_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> dict[str, Any]:
    items, total = svc.list_incidents_enriched(
        status=status_filter,
        severity=severity,
        primary_service_id=primary_service_id,
        source=source,
        run_id=run_id,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
        critical_only=principal.role == Role.ADMIN,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/{incident_id}/timeline", response_model=IncidentTimelineResponse, summary="Get chronological incident timeline")
def get_incident_timeline(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> dict[str, Any]:
    _ensure_incident_scope(svc, principal, incident_id)
    return svc.get_timeline(incident_id)


@router.get("/{incident_id}/details", response_model=IncidentDetailsResponse, summary="Get full 13-tab incident context payload")
def get_incident_details(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> dict[str, Any]:
    _ensure_incident_scope(svc, principal, incident_id)
    return svc.get_incident_details(incident_id)


@router.get("/{incident_id}/telemetry", response_model=IncidentTelemetryResponse, summary="On-demand Prometheus, redacted Loki, and Tempo context for an incident")
def get_incident_telemetry(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> dict[str, Any]:
    inc = _ensure_incident_scope(svc, principal, incident_id)
    svc_names, _, _ = svc.repo.batch_enrichment_maps([incident_id])
    svc_name = svc_names.get(inc.primary_service_id) if inc.primary_service_id else None
    has_prom = svc_name not in (None, "frontend", "mysql-db")

    start_utc = (inc.started_at.replace(tzinfo=timezone.utc) if inc.started_at else datetime.now(timezone.utc)) - timedelta(minutes=5)
    end_utc = (inc.resolved_at.replace(tzinfo=timezone.utc) if inc.resolved_at else datetime.now(timezone.utc)) + timedelta(minutes=2)
    now = datetime.now(timezone.utc)
    if end_utc > now:
        end_utc = now
    if end_utc <= start_utc:
        start_utc = end_utc - timedelta(minutes=15)

    metrics: dict[str, Any] = {"source_available": False, "values": {}}
    if has_prom and svc_name:
        try:
            ov = telemetry.get_overview(service=svc_name, window_minutes=15)
            mat = (ov.get("service_matrix") or {}).get(svc_name, {})
            metrics = {
                "source_available": bool(ov.get("source_available", {}).get("prometheus")),
                "values": mat,
                "series": ov.get("series") or {},
            }
        except Exception:
            metrics = {"source_available": False, "values": {}}

    logs_res = telemetry.query_logs(service=svc_name, start_utc=start_utc, end_utc=end_utc, limit=25) if svc_name else None
    traces_res = telemetry.query_traces(service=svc_name, limit=10) if svc_name else None

    grafana_base = "http://127.0.0.1:3000"
    dash_url = (
        f"{grafana_base}/d/cinebook-app-obs/cinebook-application-observability?var-service={quote(svc_name)}&from=now-1h&to=now"
        if svc_name
        else f"{grafana_base}/d/cinebook-app-obs/cinebook-application-observability?from=now-1h&to=now"
    )
    loki_explore = (
        f"{grafana_base}/explore?orgId=1&left="
        + quote(f'{{"datasource":"aura-loki","queries":[{{"refId":"A","expr":"{{service=\\"{svc_name}\\"}}"}}]}}')
        if svc_name
        else f"{grafana_base}/explore"
    )
    tempo_explore = (
        f"{grafana_base}/explore?orgId=1&left="
        + quote(f'{{"datasource":"aura-tempo","queries":[{{"refId":"A","queryType":"traceqlSearch"}}]}}')
    )

    return {
        "incident_id": incident_id,
        "service_name": svc_name,
        "window": {"start_utc": start_utc.isoformat(), "end_utc": end_utc.isoformat()},
        "metrics": metrics,
        "logs": {
            "source_available": logs_res.source_available if logs_res else False,
            "entries": [
                {
                    "observed_at": lg.observed_at.isoformat(),
                    "severity": lg.severity,
                    "trace_id": lg.trace_id,
                    "message": lg.summary_redacted,
                }
                for lg in (logs_res.signals if logs_res else [])
            ],
        },
        "traces": {
            "source_available": traces_res.source_available if traces_res else False,
            "items": traces_res.traces if traces_res else [],
        },
        "grafana_links": {
            "dashboard": dash_url,
            "loki_explore": loki_explore,
            "tempo_explore": tempo_explore,
        },
    }


@router.get("/{incident_id}", response_model=IncidentDto, summary="Get single incident detail")
def get_incident(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(_ensure_incident_scope(svc, principal, incident_id))


@router.patch("/{incident_id}", response_model=IncidentDto, summary="Update incident metadata or status")
def update_incident(
    incident_id: int,
    req: IncidentUpdateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(svc.update_incident(incident_id, req, principal=principal))


@router.patch("/{incident_id}/status", response_model=IncidentDto, summary="Validated incident lifecycle transition")
def update_incident_status(
    incident_id: int,
    req: IncidentStatusUpdateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(
        svc.transition_status(
            incident_id,
            target_status=req.target_status,
            rationale=req.rationale,
            principal=principal,
        )
    )


@router.get("/{incident_id}/evidence", response_model=PaginatedResponse[EvidenceDto], summary="List evidence linked to an incident")
def list_incident_evidence(
    incident_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_viewer),
    inc_svc: IncidentService = Depends(get_incident_service),
    ev_svc: EvidenceService = Depends(get_evidence_service),
) -> PaginatedResponse[EvidenceDto]:
    _ensure_incident_scope(inc_svc, principal, incident_id)
    items, total = ev_svc.list_evidence(incident_id=incident_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[EvidenceDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{incident_id}/evidence", response_model=EvidenceDto, status_code=status.HTTP_201_CREATED, summary="Link new redacted evidence to an incident")
def attach_incident_evidence(
    incident_id: int,
    req: EvidenceCreateRequest,
    response: Response,
    principal: Principal = Depends(require_operator),
    ev_svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    payload = req.model_copy(update={"incident_id": incident_id})
    item, created = ev_svc.register_evidence(payload, principal=principal)
    if not created:
        response.status_code = status.HTTP_200_OK
    return EvidenceDto.model_validate(item)
