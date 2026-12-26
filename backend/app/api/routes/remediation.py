from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ...core.rate_limit import enforce_rate_limit, sensitive_op_limiter
from ...core.security import Principal
from ...database import get_db
from ...models import RecoveryApproval, RecoveryExecution, RecoveryVerification, RemediationAction
from ...schemas.remediation import (
    ApprovalDecisionRequest,
    RecommendRequest,
    RecoveryApprovalDto,
    RecoveryExecutionDto,
    RecoveryVerificationDto,
    RemediationActionDto,
    SimulateRequest,
)
from ...services import RemediationService
from ..deps import get_remediation_service, require_approver, require_operator, require_viewer

router = APIRouter(tags=["remediation"])


@router.get("/remediation/actions", response_model=list[dict[str, Any]], summary="List predefined SIMULATION_ONLY recovery actions")
def list_actions(
    _: Principal = Depends(require_viewer),
    svc: RemediationService = Depends(get_remediation_service),
) -> list[dict[str, Any]]:
    return svc.list_actions()


@router.get("/remediation/recommendations", response_model=list[RemediationActionDto], summary="List remediation recommendations")
def list_recommendations(
    limit: int = Query(default=50, ge=1, le=200),
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> list[RemediationActionDto]:
    rows = db.query(RemediationAction).order_by(desc(RemediationAction.created_at)).limit(limit).all()
    return [RemediationActionDto.model_validate(r) for r in rows]


@router.get("/remediation/recommendations/{rec_id}", response_model=RemediationActionDto, summary="Get remediation recommendation by ID")
def get_recommendation(
    rec_id: int,
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> RemediationActionDto:
    row = db.query(RemediationAction).filter(RemediationAction.action_id == rec_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Recommendation {rec_id} not found.")
    return RemediationActionDto.model_validate(row)


@router.post("/remediation/recommend/{incident_id}", summary="Generate policy-checked SIMULATION_ONLY recommendation")
def recommend(
    incident_id: int,
    req: RecommendRequest = RecommendRequest(),
    principal: Principal = Depends(require_operator),
    svc: RemediationService = Depends(get_remediation_service),
) -> dict[str, Any]:
    action, apr = svc.recommend(
        incident_id,
        target_service=req.target_service,
        top_cause_category=req.top_cause_category,
        evidence_coverage=req.evidence_coverage,
        normalized_entropy=req.normalized_entropy,
        approval_ttl_minutes=req.approval_ttl_minutes,
        principal=principal,
    )
    return {
        "recommendation": RemediationActionDto.model_validate(action).model_dump(mode="json"),
        "approval": RecoveryApprovalDto.model_validate(apr).model_dump(mode="json") if apr else None,
    }


@router.get("/approvals", response_model=list[RecoveryApprovalDto], summary="List approval requests")
def list_approvals(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> list[RecoveryApprovalDto]:
    q = db.query(RecoveryApproval)
    if status:
        q = q.filter(RecoveryApproval.status == status)
    return [RecoveryApprovalDto.model_validate(r) for r in q.order_by(desc(RecoveryApproval.created_at)).limit(limit).all()]


@router.post("/approvals/{approval_id}/approve", response_model=RecoveryApprovalDto, summary="Approve remediation simulation")
def approve(
    approval_id: int,
    req: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    principal: Principal = Depends(require_approver),
    svc: RemediationService = Depends(get_remediation_service),
) -> RecoveryApprovalDto:
    return RecoveryApprovalDto.model_validate(svc.decide_approval(approval_id, approve=True, rationale=req.rationale, principal=principal))


@router.post("/approvals/{approval_id}/reject", response_model=RecoveryApprovalDto, summary="Reject remediation simulation")
def reject(
    approval_id: int,
    req: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    principal: Principal = Depends(require_approver),
    svc: RemediationService = Depends(get_remediation_service),
) -> RecoveryApprovalDto:
    return RecoveryApprovalDto.model_validate(svc.decide_approval(approval_id, approve=False, rationale=req.rationale, principal=principal))


@router.post("/remediation/simulate/{rec_id}", summary="Execute strictly SIMULATION_ONLY recovery action")
def simulate(
    rec_id: int,
    request: Request,
    req: SimulateRequest = SimulateRequest(),
    principal: Principal = Depends(require_operator),
    svc: RemediationService = Depends(get_remediation_service),
) -> dict[str, Any]:
    enforce_rate_limit(sensitive_op_limiter, request, "remediation_simulate")
    exec_row, ver_row = svc.simulate(
        rec_id,
        scenario=req.scenario,
        idempotency_key=req.idempotency_key,
        simulate_rollback_failure=req.simulate_rollback_failure,
        principal=principal,
    )
    return {
        "execution": RecoveryExecutionDto.model_validate(exec_row).model_dump(mode="json"),
        "verification": RecoveryVerificationDto.model_validate(ver_row).model_dump(mode="json") if ver_row else None,
    }


@router.get("/remediation/executions/{execution_id}", response_model=RecoveryExecutionDto, summary="Get simulated execution record")
def get_execution(
    execution_id: int,
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> RecoveryExecutionDto:
    row = db.query(RecoveryExecution).filter(RecoveryExecution.rec_execution_id == execution_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Execution {execution_id} not found.")
    return RecoveryExecutionDto.model_validate(row)


@router.get("/verification/{execution_id}", response_model=RecoveryVerificationDto, summary="Get post-recovery simulated verification")
def get_verification(
    execution_id: int,
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> RecoveryVerificationDto:
    row = db.query(RecoveryVerification).filter(RecoveryVerification.rec_execution_id == execution_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Verification for execution {execution_id} not found.")
    return RecoveryVerificationDto.model_validate(row)


@router.get("/remediation/history/{incident_id}", summary="Get full remediation history for an incident")
def get_history(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    actions = db.query(RemediationAction).filter(RemediationAction.incident_id == incident_id).order_by(desc(RemediationAction.created_at)).all()
    execs = db.query(RecoveryExecution).filter(RecoveryExecution.incident_id == incident_id).order_by(desc(RecoveryExecution.started_at)).all()
    return {
        "incident_id": incident_id,
        "recommendations": [RemediationActionDto.model_validate(a).model_dump(mode="json") for a in actions],
        "executions": [RecoveryExecutionDto.model_validate(e).model_dump(mode="json") for e in execs],
    }
