from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from ...core.security import Principal, Role
from ...models.remediation import RecoveryApproval
from ...invariants import BusinessObservation
from ...schemas.responses import InvariantSchedulerStatusResponse
from ...schemas.invariants import (
    InvariantDefDto,
    InvariantEvaluateRequest,
    InvariantEvaluationDto,
    InvariantSummaryResponse,
)
from ...services import InvariantService
from ..deps import get_invariant_scheduler, get_invariant_service, require_operator, require_viewer

router = APIRouter(prefix="/invariants", tags=["invariants"])


@router.get("", response_model=list[InvariantDefDto], summary="List all registered behavioral invariants")
def list_invariants(
    _: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantDefDto]:
    return [InvariantDefDto.model_validate(x) for x in svc.list_definitions()]


@router.get("/summary", response_model=InvariantSummaryResponse, summary="Summary counts of invariants and evaluations")
def get_invariants_summary(
    operational_only: bool = Query(default=False, description="When true, exclude FIXTURE, SIMULATED, and MANUAL_TEST evaluations."),
    _: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> InvariantSummaryResponse:
    return InvariantSummaryResponse.model_validate(svc.get_summary(operational_only=operational_only))


@router.get("/scheduler/status", response_model=InvariantSchedulerStatusResponse, summary="Get behavioral invariant scheduler status and history")
def get_invariant_scheduler_status(
    _: Principal = Depends(require_viewer),
    scheduler=Depends(get_invariant_scheduler),
) -> dict:
    return scheduler.status()


@router.get("/evaluations", response_model=list[InvariantEvaluationDto], summary="List historical invariant evaluations")
def list_evaluations(
    status: str | None = Query(default=None),
    invariant_code: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude FIXTURE, SIMULATED, and MANUAL_TEST evaluations."),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantEvaluationDto]:
    return [
        InvariantEvaluationDto.model_validate(x)
        for x in svc.list_evaluations(
            status=status,
            invariant_code=invariant_code,
            source_type=source_type,
            severity=severity,
            operational_only=operational_only,
            linked_approval_only=principal.role == Role.APPROVER,
            limit=limit,
        )
    ]


@router.get("/violations", response_model=list[InvariantEvaluationDto], summary="List confirmed FAILED invariant violations")
def list_violations(
    operational_only: bool = Query(default=False, description="When true, exclude FIXTURE, SIMULATED, and MANUAL_TEST evaluations."),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantEvaluationDto]:
    return [
        InvariantEvaluationDto.model_validate(x)
        for x in svc.list_evaluations(
            status="FAILED",
            operational_only=operational_only,
            linked_approval_only=principal.role == Role.APPROVER,
            limit=limit,
        )
    ]


@router.get("/service/{service_id}", response_model=list[InvariantEvaluationDto], summary="List evaluations for a service")
def list_service_evaluations(
    service_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantEvaluationDto]:
    return [
        InvariantEvaluationDto.model_validate(x)
        for x in svc.list_evaluations(
            service_id=service_id,
            linked_approval_only=principal.role == Role.APPROVER,
            limit=limit,
        )
    ]


@router.get("/incidents/{incident_id}", response_model=list[InvariantEvaluationDto], summary="List evaluations linked to an incident")
def list_incident_evaluations(
    incident_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantEvaluationDto]:
    if principal.role == Role.APPROVER:
        linked = (
            svc.db.query(RecoveryApproval.approval_id)
            .filter(RecoveryApproval.incident_id == incident_id)
            .first()
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return [InvariantEvaluationDto.model_validate(x) for x in svc.list_evaluations(incident_id=incident_id, limit=limit)]


@router.get("/{invariant_id}", response_model=InvariantDefDto, summary="Get single behavioral invariant definition")
def get_invariant(
    invariant_id: str,
    _: Principal = Depends(require_viewer),
    svc: InvariantService = Depends(get_invariant_service),
) -> InvariantDefDto:
    return InvariantDefDto.model_validate(svc.get_definition(invariant_id))


@router.post("/evaluate-all", response_model=list[InvariantEvaluationDto], summary="Evaluate all enabled invariants (read-only)")
def evaluate_all_invariants(
    principal: Principal = Depends(require_operator),
    svc: InvariantService = Depends(get_invariant_service),
) -> list[InvariantEvaluationDto]:
    return [InvariantEvaluationDto.model_validate(x) for x in svc.evaluate_all(principal=principal)]


@router.post("/{invariant_id}/evaluate", response_model=InvariantEvaluationDto, summary="Evaluate one invariant (live or controlled fixture)")
def evaluate_single_invariant(
    invariant_id: str,
    req: InvariantEvaluateRequest | None = None,
    principal: Principal = Depends(require_operator),
    svc: InvariantService = Depends(get_invariant_service),
) -> InvariantEvaluationDto:
    obs: BusinessObservation | None = None
    if req is not None and req.data is not None:
        defn = svc.get_definition(invariant_id)
        obs = BusinessObservation(
            invariant_code=invariant_id,
            service_name=defn["primary_service"],
            workflow=defn["workflow"],
            workflow_ref=req.workflow_ref,
            observed_at=datetime.now(timezone.utc),
            data=req.data,
            source_type=req.source_type,
            external_ref=f"fixture://{invariant_id}/{req.workflow_ref or 'manual'}",
            http_status=req.http_status,
            infrastructure_status=req.infrastructure_status,
            is_pending=req.is_pending,
            event_age_sec=req.event_age_sec,
            duplicate_key=req.duplicate_key,
        )
    row = svc.evaluate_one(invariant_id, observation=obs, principal=principal)
    return InvariantEvaluationDto.model_validate(row)
