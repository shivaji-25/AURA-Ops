from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse

from ...core.security import Principal, Role
from ...models.remediation import RecoveryApproval
from ...schemas.common import PaginatedResponse
from ...schemas.responses import (
    RcaCompareResponse,
    RcaEvidenceResponse,
    RcaIncidentContextResponse,
    RcaIncidentsListResponse,
    RcaSummaryResponse,
)
from ...schemas.rca import (
    RcaAnalysisDto,
    RcaAnalyzeRequest,
    RcaFullResponse,
    RootCauseCandidateDto,
)
from ...services import RcaService
from ..deps import get_rca_service, require_operator, require_viewer

router = APIRouter(prefix="/rca", tags=["rca"])


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _ensure_rca_incident_scope(svc: RcaService, principal: Principal, incident_id: int) -> None:
    if principal.role == Role.APPROVER:
        linked = (
            svc.db.query(RecoveryApproval.approval_id)
            .filter(RecoveryApproval.incident_id == incident_id)
            .first()
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")


@router.get("/summary", response_model=RcaSummaryResponse, summary="Full-dataset RCA KPIs across all persisted analyses")
def get_rca_summary(
    operational_only: bool = Query(default=False, description="When true, exclude MANUAL_TEST, SIMULATED, FIXTURE, and integration-test artifacts."),
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    return svc.get_summary(
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
    )


@router.get("/incidents", response_model=RcaIncidentsListResponse, summary="Paginated incident selector enriched with latest RCA status")
def list_rca_incidents(
    q: str | None = Query(default=None, max_length=128),
    service_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude MANUAL_TEST, SIMULATED, FIXTURE, and integration-test artifacts."),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    items, total = svc.list_selector_incidents(
        q=q,
        service_id=service_id,
        severity=severity,
        status=status,
        start_utc=_naive(start_utc),
        end_utc=_naive(end_utc),
        operational_only=operational_only,
        linked_approval_only=principal.role == Role.APPROVER,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/compare", response_model=RcaCompareResponse, summary="Compare two historical RCA analyses side by side")
def compare_rca_analyses(
    base_id: str = Query(..., min_length=1, max_length=64),
    target_id: str = Query(..., min_length=1, max_length=64),
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    if principal.role == Role.APPROVER:
        base_a, _ = svc.get_by_analysis_id(base_id)
        target_a, _ = svc.get_by_analysis_id(target_id)
        _ensure_rca_incident_scope(svc, principal, base_a.incident_id)
        _ensure_rca_incident_scope(svc, principal, target_a.incident_id)
    return svc.compare_analyses(base_id, target_id)


@router.post("/analyze/{incident_id}", response_model=RcaFullResponse, summary="Execute evidence-supported RCA for an incident")
def analyze_incident(
    incident_id: int,
    req: RcaAnalyzeRequest,
    principal: Principal = Depends(require_operator),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.run_analysis(
        incident_id,
        pre_minutes=req.pre_minutes,
        incident_minutes=req.incident_minutes,
        post_minutes=req.post_minutes,
        mode=req.mode,
        max_hops=req.max_hops,
        principal=principal,
    )
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=svc.enrich_candidates(candidates),
    )


@router.get("/incidents/{incident_id}/context", response_model=RcaIncidentContextResponse, summary="Full Module 05 RCA dashboard context for an incident (read-only)")
def get_rca_incident_context(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    _ensure_rca_incident_scope(svc, principal, incident_id)
    return svc.get_incident_context_bundle(incident_id)


@router.get("/incidents/{incident_id}", response_model=RcaFullResponse, summary="Get latest RCA result for an incident")
def get_latest_rca(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    _ensure_rca_incident_scope(svc, principal, incident_id)
    analysis, candidates = svc.get_latest(incident_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=svc.enrich_candidates(candidates),
    )


@router.get("/incidents/{incident_id}/candidates", response_model=list[RootCauseCandidateDto], summary="Get ranked candidates for latest RCA")
def get_rca_candidates(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> list[RootCauseCandidateDto]:
    _ensure_rca_incident_scope(svc, principal, incident_id)
    _, candidates = svc.get_latest(incident_id)
    return svc.enrich_candidates(candidates)


@router.get("/incidents/{incident_id}/evidence", response_model=RcaEvidenceResponse, summary="Get classified supporting/contradicting/missing evidence for latest RCA")
def get_rca_evidence(
    incident_id: int,
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    _ensure_rca_incident_scope(svc, principal, incident_id)
    analysis, candidates = svc.get_latest(incident_id)
    cand_dtos = svc.enrich_candidates(candidates)
    return {
        "analysis_id": analysis.analysis_id,
        "incident_id": incident_id,
        "candidates": [
            {
                "cause_code": c.cause_code,
                "service_name": c.service_name,
                "supporting": c.supporting_evidence_json,
                "contradicting": c.contradicting_evidence_json,
                "missing": c.missing_evidence_json,
                "unresolved_questions": c.unresolved_questions_json,
            }
            for c in cand_dtos
        ],
    }


@router.get("/incidents/{incident_id}/history", response_model=PaginatedResponse[RcaAnalysisDto], summary="List historical versioned RCA runs")
def get_rca_history(
    incident_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> PaginatedResponse[RcaAnalysisDto]:
    _ensure_rca_incident_scope(svc, principal, incident_id)
    items, total = svc.list_history(incident_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[RcaAnalysisDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/analyses/{analysis_id}/export", response_class=PlainTextResponse, summary="Export sanitized RCA report as JSON or formula-safe CSV")
def export_rca_report(
    analysis_id: str,
    format: Literal["json", "csv"] = Query(default="json"),
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> PlainTextResponse:
    if principal.role == Role.APPROVER:
        analysis, _ = svc.get_by_analysis_id(analysis_id)
        _ensure_rca_incident_scope(svc, principal, analysis.incident_id)
    content, media_type = svc.export_analysis_report(analysis_id, fmt=format)
    ext = "csv" if format == "csv" else "json"
    return PlainTextResponse(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="aura-ops-{analysis_id}.{ext}"'},
    )


@router.get("/analyses/{analysis_id}", response_model=RcaFullResponse, summary="Retrieve a specific historical RCA run")
def get_rca_analysis(
    analysis_id: str,
    principal: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.get_by_analysis_id(analysis_id)
    _ensure_rca_incident_scope(svc, principal, analysis.incident_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=svc.enrich_candidates(candidates),
    )
