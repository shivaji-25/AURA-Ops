from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from ...core.rate_limit import enforce_rate_limit, sensitive_op_limiter
from ...core.security import Principal
from ...diagnostics import ProbeRegistry
from ...schemas.diagnostics import (
    DiagnosticRunRequest,
    DiagnosticSessionDto,
    DiagnosticSessionFullResponse,
    ProbeExecutionDto,
)
from ...schemas.responses import (
    DiagnosticProbesResponse,
    DiagnosticUncertaintyResponse,
    DiagnosticUtilitiesResponse,
)
from ...services import DiagnosticsService
from ..deps import get_diagnostics_service, require_operator

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("/probes", response_model=DiagnosticProbesResponse, summary="List registered allowlisted read-only diagnostic probes")
def list_probes(_: Principal = Depends(require_operator)) -> dict[str, Any]:
    all_probes = [asdict(p) for p in ProbeRegistry.with_behavioral_probes().list_all()]
    behavioral_count = sum(1 for p in all_probes if p.get("metadata", {}).get("invariant_code") is not None)
    return {
        "probes": all_probes,
        "operational_count": len(all_probes) - behavioral_count,
        "behavioral_count": behavioral_count,
    }


@router.get("/incidents/{incident_id}/uncertainty", response_model=DiagnosticUncertaintyResponse, summary="Estimate candidate beliefs & Shannon entropy (read-only)")
def get_incident_uncertainty(
    incident_id: int,
    temperature: float = Query(default=1.0, gt=0.0, le=20.0),
    _: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> dict[str, Any]:
    return svc.get_uncertainty(incident_id, temperature=temperature)


@router.get("/incidents/{incident_id}/utilities", response_model=DiagnosticUtilitiesResponse, summary="Compute Utility(q)=IG(q)/Cost(q) for all probes (read-only)")
def get_incident_probe_utilities(
    incident_id: int,
    budget_remaining: float = Query(default=10.0, gt=0.0, le=50.0),
    min_information_gain: float = Query(default=0.01, ge=0.0, le=5.0),
    temperature: float = Query(default=1.0, gt=0.0, le=20.0),
    principal: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> dict[str, Any]:
    return svc.get_utilities(
        incident_id,
        actor_role=principal.role.value,
        budget_remaining=budget_remaining,
        min_information_gain=min_information_gain,
        temperature=temperature,
    )


@router.post("/incidents/{incident_id}/evaluate", response_model=DiagnosticUtilitiesResponse, summary="Dry-run probe utility ranking without executing any probe")
def evaluate_probes_dry_run(
    incident_id: int,
    req: DiagnosticRunRequest,
    principal: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> dict[str, Any]:
    return svc.get_utilities(
        incident_id,
        actor_role=principal.role.value,
        budget_remaining=req.max_cost_budget,
        min_information_gain=req.min_information_gain,
        temperature=req.temperature,
    )


@router.post("/incidents/{incident_id}/run", response_model=DiagnosticSessionFullResponse, summary="Execute bounded uncertainty-guided diagnostic session")
def run_diagnostic_session(
    incident_id: int,
    req: DiagnosticRunRequest,
    request: Request,
    principal: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> DiagnosticSessionFullResponse:
    enforce_rate_limit(sensitive_op_limiter, request, "diagnostics_run")
    sess, execs = svc.run_session(
        incident_id,
        strategy=req.strategy,
        max_probes=req.max_probes,
        max_cost_budget=req.max_cost_budget,
        min_information_gain=req.min_information_gain,
        temperature=req.temperature,
        random_seed=req.random_seed,
        principal=principal,
    )
    return DiagnosticSessionFullResponse(
        session=DiagnosticSessionDto.model_validate(sess),
        executions=[ProbeExecutionDto.model_validate(e) for e in execs],
    )


@router.get("/sessions/{session_id}", response_model=DiagnosticSessionFullResponse, summary="Get diagnostic session and probe executions")
def get_diagnostic_session(
    session_id: str,
    _: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> DiagnosticSessionFullResponse:
    sess, execs = svc.get_session(session_id)
    return DiagnosticSessionFullResponse(
        session=DiagnosticSessionDto.model_validate(sess),
        executions=[ProbeExecutionDto.model_validate(e) for e in execs],
    )


@router.get("/incidents/{incident_id}/history", response_model=list[DiagnosticSessionDto], summary="List historical diagnostic sessions for an incident")
def get_diagnostic_history(
    incident_id: int,
    _: Principal = Depends(require_operator),
    svc: DiagnosticsService = Depends(get_diagnostics_service),
) -> list[DiagnosticSessionDto]:
    return [DiagnosticSessionDto.model_validate(s) for s in svc.list_history(incident_id)]
