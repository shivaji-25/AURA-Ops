from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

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
        candidates=[RootCauseCandidateDto.model_validate(c) for c in candidates],
    )


@router.get("/incidents/{incident_id}", response_model=RcaFullResponse, summary="Get latest RCA result for an incident")
def get_latest_rca(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.get_latest(incident_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=[RootCauseCandidateDto.model_validate(c) for c in candidates],
    )


@router.get("/incidents/{incident_id}/candidates", response_model=list[RootCauseCandidateDto], summary="Get ranked candidates for latest RCA")
def get_rca_candidates(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> list[RootCauseCandidateDto]:
    _, candidates = svc.get_latest(incident_id)
    return [RootCauseCandidateDto.model_validate(c) for c in candidates]


@router.get("/incidents/{incident_id}/evidence", summary="Get classified supporting/contradicting/missing evidence for latest RCA")
def get_rca_evidence(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> dict[str, Any]:
    analysis, candidates = svc.get_latest(incident_id)
    return {
        "analysis_id": analysis.analysis_id,
        "incident_id": incident_id,
        "candidates": [
            {
                "cause_code": c.cause_code,
                "supporting": c.supporting_evidence_json,
                "contradicting": c.contradicting_evidence_json,
                "missing": c.missing_evidence_json,
                "unresolved_questions": c.unresolved_questions_json,
            }
            for c in candidates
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


@router.get("/analyses/{analysis_id}", response_model=RcaFullResponse, summary="Retrieve a specific historical RCA run")
def get_rca_analysis(
    analysis_id: str,
    _: Principal = Depends(require_viewer),
    svc: RcaService = Depends(get_rca_service),
) -> RcaFullResponse:
    analysis, candidates = svc.get_by_analysis_id(analysis_id)
    return RcaFullResponse(
        analysis=RcaAnalysisDto.model_validate(analysis),
        candidates=[RootCauseCandidateDto.model_validate(c) for c in candidates],
    )
