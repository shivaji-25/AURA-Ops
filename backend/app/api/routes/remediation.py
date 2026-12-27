from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ...core.rate_limit import enforce_rate_limit, sensitive_op_limiter
from ...core.security import Principal, Role
from ...database import get_db
from ...models import RecoveryApproval, RecoveryExecution, RecoveryVerification, RemediationAction
from ...repositories.evidence_repo import _operational_incident_ids_subquery
from sqlalchemy import select
from ...schemas.remediation import (
    ApprovalDecisionRequest,
    RecommendRequest,
    RecoveryApprovalDto,
    RecoveryExecutionDto,
    RecoveryVerificationDto,
    RemediationActionDto,
    SimulateRequest,
)
from ...schemas.responses import (
    ExecutionWithVerificationDto,
    RecommendResponse,
    RecoveryActionSpecDto,
    RemediationHistoryResponse,
    SimulateResponse,
)
from ...services import RemediationService
from ..deps import (
    get_remediation_service,
    require_approver,
    require_operator,
    require_remediation_reader,
)

router = APIRouter(tags=["remediation"])


@router.get("/remediation/actions", response_model=list[RecoveryActionSpecDto], summary="List predefined SIMULATION_ONLY recovery actions")
def list_actions(
    _: Principal = Depends(require_remediation_reader),
    svc: RemediationService = Depends(get_remediation_service),
) -> list[dict[str, Any]]:
    return svc.list_actions()


@router.get("/remediation/recommendations", response_model=list[RemediationActionDto], summary="List remediation recommendations")
def list_recommendations(
    operational_only: bool = Query(default=False, description="When true, exclude recommendations linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> list[RemediationActionDto]:
    q = db.query(RemediationAction)
    if principal.role == Role.APPROVER:
        q = q.filter(RemediationAction.action_id.in_(select(RecoveryApproval.action_id)))
    if operational_only:
        q = q.filter(RemediationAction.incident_id.in_(_operational_incident_ids_subquery()))
    rows = q.order_by(desc(RemediationAction.created_at)).limit(limit).all()
    return [RemediationActionDto.model_validate(r) for r in rows]


@router.get("/remediation/recommendations/{rec_id}", response_model=RemediationActionDto, summary="Get remediation recommendation by ID")
def get_recommendation(
    rec_id: int,
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> RemediationActionDto:
    row = db.query(RemediationAction).filter(RemediationAction.action_id == rec_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Recommendation {rec_id} not found.")
    if principal.role == Role.APPROVER:
        linked = db.query(RecoveryApproval.approval_id).filter(RecoveryApproval.action_id == rec_id).first()
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Recommendation {rec_id} not found.")
    return RemediationActionDto.model_validate(row)


@router.post("/remediation/recommend/{incident_id}", response_model=RecommendResponse, summary="Generate policy-checked SIMULATION_ONLY recommendation")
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
    operational_only: bool = Query(default=False, description="When true, exclude approvals linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> list[RecoveryApprovalDto]:
    q = db.query(RecoveryApproval)
    if principal.role == Role.OPERATOR:
        q = q.filter(RecoveryApproval.requested_by == principal.subject)
    if operational_only:
        q = q.filter(RecoveryApproval.incident_id.in_(_operational_incident_ids_subquery()))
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


@router.post("/approvals/{approval_id}/request-investigation", response_model=RecoveryApprovalDto, summary="Reject premature approval and return incident to INVESTIGATING")
def request_investigation(
    approval_id: int,
    req: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    principal: Principal = Depends(require_approver),
    svc: RemediationService = Depends(get_remediation_service),
) -> RecoveryApprovalDto:
    return RecoveryApprovalDto.model_validate(
        svc.request_further_investigation(approval_id, rationale=req.rationale, principal=principal)
    )


@router.post("/remediation/simulate/{rec_id}", response_model=SimulateResponse, summary="Execute strictly SIMULATION_ONLY recovery action")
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
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> RecoveryExecutionDto:
    row = db.query(RecoveryExecution).filter(RecoveryExecution.rec_execution_id == execution_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Execution {execution_id} not found.")
    if principal.role == Role.APPROVER:
        linked = db.query(RecoveryApproval.approval_id).filter(RecoveryApproval.incident_id == row.incident_id).first()
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Execution {execution_id} not found.")
    return RecoveryExecutionDto.model_validate(row)


@router.get("/verification/executions", response_model=list[ExecutionWithVerificationDto], summary="List recovery executions enriched with latest verification (read-only)")
def list_executions_with_verification(
    incident_id: int | None = Query(default=None),
    operational_only: bool = Query(default=False, description="When true, exclude executions linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents."),
    limit: int = Query(default=100, ge=1, le=200),
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(RecoveryExecution)
    if principal.role == Role.APPROVER:
        q = q.filter(RecoveryExecution.incident_id.in_(select(RecoveryApproval.incident_id)))
    if operational_only:
        q = q.filter(RecoveryExecution.incident_id.in_(_operational_incident_ids_subquery()))
    if incident_id is not None:
        q = q.filter(RecoveryExecution.incident_id == incident_id)
    execs = q.order_by(desc(RecoveryExecution.started_at)).limit(limit).all()
    if not execs:
        return []
    exec_ids = [e.rec_execution_id for e in execs]
    action_ids = list({e.action_id for e in execs})
    verifs = (
        db.query(RecoveryVerification)
        .filter(RecoveryVerification.rec_execution_id.in_(exec_ids))
        .order_by(desc(RecoveryVerification.verified_at), desc(RecoveryVerification.verification_id))
        .all()
    )
    verif_map: dict[int, RecoveryVerification] = {}
    for v in verifs:
        verif_map.setdefault(v.rec_execution_id, v)
    recs = db.query(RemediationAction).filter(RemediationAction.action_id.in_(action_ids)).all()
    rec_map = {r.action_id: r for r in recs}

    out: list[dict[str, Any]] = []
    for e in execs:
        v = verif_map.get(e.rec_execution_id)
        rec = rec_map.get(e.action_id)
        out.append(
            {
                "execution": RecoveryExecutionDto.model_validate(e).model_dump(mode="json"),
                "verification": RecoveryVerificationDto.model_validate(v).model_dump(mode="json") if v else None,
                "action_code": rec.action_code if rec else None,
                "target_service_name": rec.target_service_name if rec else None,
                "risk_level": rec.risk_level if rec else None,
                "rca_analysis_id": rec.rca_analysis_id if rec else None,
            }
        )
    return out


@router.get("/verification/{execution_id}", response_model=RecoveryVerificationDto, summary="Get post-recovery simulated verification")
def get_verification(
    execution_id: int,
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> RecoveryVerificationDto:
    row = db.query(RecoveryVerification).filter(RecoveryVerification.rec_execution_id == execution_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Verification for execution {execution_id} not found.")
    if principal.role == Role.APPROVER:
        ex = db.query(RecoveryExecution).filter(RecoveryExecution.rec_execution_id == execution_id).first()
        linked = (
            db.query(RecoveryApproval.approval_id).filter(RecoveryApproval.incident_id == ex.incident_id).first()
            if ex is not None
            else None
        )
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Verification for execution {execution_id} not found.")
    return RecoveryVerificationDto.model_validate(row)


@router.get("/remediation/history/{incident_id}", response_model=RemediationHistoryResponse, summary="Get full remediation history for an incident")
def get_history(
    incident_id: int,
    principal: Principal = Depends(require_remediation_reader),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if principal.role == Role.APPROVER:
        linked = db.query(RecoveryApproval.approval_id).filter(RecoveryApproval.incident_id == incident_id).first()
        if linked is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    actions = db.query(RemediationAction).filter(RemediationAction.incident_id == incident_id).order_by(desc(RemediationAction.created_at)).all()
    execs = db.query(RecoveryExecution).filter(RecoveryExecution.incident_id == incident_id).order_by(desc(RecoveryExecution.started_at)).all()
    return {
        "incident_id": incident_id,
        "recommendations": [RemediationActionDto.model_validate(a).model_dump(mode="json") for a in actions],
        "executions": [RecoveryExecutionDto.model_validate(e).model_dump(mode="json") for e in execs],
    }
