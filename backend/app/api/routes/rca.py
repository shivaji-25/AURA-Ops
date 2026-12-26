from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse

from ...core.security import Principal
from ...schemas.common import PaginatedResponse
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


@router.get("/summary", summary="Full-dataset RCA KPIs across all persisted analyses")
def get_rca_summary(
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    return svc.get_summary()


@router.get("/incidents", summary="Paginated incident selector enriched with latest RCA status")
def list_rca_incidents(
    q: str | None = Query(default=None, max_length=128),
    service_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    items, total = svc.list_selector_incidents(
        q=q,
        service_id=service_id,
        severity=severity,
        status=status,
        start_utc=_naive(start_utc),
        end_utc=_naive(end_utc),
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/compare", summary="Compare two historical RCA analyses side by side")
def compare_rca_analyses(
    base_id: str = Query(..., min_length=1, max_length=64),
    target_id: str = Query(..., min_length=1, max_length=64),
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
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


@router.get("/incidents/{incident_id}/context", summary="Full Module 05 RCA dashboard context for an incident (read-only)")
def get_rca_incident_context(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    return svc.get_incident_context_bundle(incident_id)


@router.get("/incidents/{incident_id}", response_model=RcaFullResponse, summary="Get latest RCA result for an incident")
def get_latest_rca(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.get_latest(incident_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=svc.enrich_candidates(candidates),
    )


@router.get("/incidents/{incident_id}/candidates", response_model=list[RootCauseCandidateDto], summary="Get ranked candidates for latest RCA")
def get_rca_candidates(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> list[RootCauseCandidateDto]:
    _, candidates = svc.get_latest(incident_id)
    return svc.enrich_candidates(candidates)


@router.get("/incidents/{incident_id}/evidence", summary="Get classified supporting/contradicting/missing evidence for latest RCA")
def get_rca_evidence(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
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
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> PaginatedResponse[RcaAnalysisDto]:
    items, total = svc.list_history(incident_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[RcaAnalysisDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/analyses/{analysis_id}/export", summary="Export sanitized RCA report as JSON or formula-safe CSV")
def export_rca_report(
    analysis_id: str,
    format: Literal["json", "csv"] = Query(default="json"),
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> PlainTextResponse:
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
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.get_by_analysis_id(analysis_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=svc.enrich_candidates(candidates),
    )
