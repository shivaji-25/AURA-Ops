from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...core.config import Settings, get_settings
from ...core.security import Principal
from ...database import get_db
from ...models import RecoveryApproval
from ...services import (
    AuditService,
    IncidentWorkflowService,
    NotificationService,
    get_automation_enabled,
    set_automation_enabled,
)
from ..deps import (
    get_incident_workflow_service,
    get_notification_service,
    require_admin,
    require_operator,
    require_viewer,
)

router = APIRouter(tags=["notifications"])


class NotificationDeliveryDto(BaseModel):
    delivery_id: int
    channel: str
    attempt_no: int
    status: str
    provider_message_id: str | None = None
    error_redacted: str | None = None
    attempted_at: str | None = None


class NotificationItemDto(BaseModel):
    notification_id: int
    notification_uid: str
    incident_id: int | None = None
    service_name: str
    event_type: str
    severity: str
    title: str
    summary_redacted: str
    impact_summary: str | None = None
    suspected_cause: str | None = None
    recommended_action: str | None = None
    recovery_risk: str | None = None
    approval_required: bool = False
    approval_id: int | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    destination_role: str
    channel: str
    delivery_status: str
    attempts: int
    max_attempts: int
    last_error: str | None = None
    next_retry_at: str | None = None
    acknowledged_by: str | None = None
    acknowledged_at: str | None = None
    escalated_at: str | None = None
    first_observed_at: str | None = None
    created_at: str | None = None
    deliveries: list[NotificationDeliveryDto] = Field(default_factory=list)


class NotificationListResponse(BaseModel):
    storage_mode: str = Field(description="MYSQL_OR_SQLITE | MIGRATION_PENDING")
    email_mode: str = Field(description="disabled | local_test")
    total: int
    items: list[NotificationItemDto]


class NotificationSummaryResponse(BaseModel):
    storage_mode: str
    email_mode: str
    total: int
    unread_count: int
    critical_unread: int
    high_unread: int
    escalated_count: int
    pending_retries: int
    pending_approvals: int
    latest_alerts: list[NotificationItemDto]


class AutomationStatusResponse(BaseModel):
    execution_mode: str = Field(description="Always SIMULATION_ONLY.")
    auto_low_risk_simulation_enabled: bool
    standing_approved_low_risk_actions: list[str]
    email_mode: str
    escalation_minutes: int
    max_retries: int


class AutomationToggleRequest(BaseModel):
    enabled: bool
    reason: str = Field(default="Operator emergency toggle", max_length=255)


class OrchestrateRequest(BaseModel):
    run_diagnostics_if_uncertain: bool = True
    max_hops: int = Field(default=2, ge=1, le=4)
    simulation_scenario: str = Field(default="SIMULATED_SUCCESS", max_length=40)
    service_down: bool = False
    affected_services_count: int = Field(default=1, ge=1, le=15)


class RetryPendingResponse(BaseModel):
    storage_mode: str
    retried: int
    accepted: int
    failed: int
    exhausted: int


class EscalateCriticalResponse(BaseModel):
    storage_mode: str
    escalated_count: int
    escalated_ids: list[int]


@router.get("/notifications", response_model=NotificationListResponse, summary="List persistent incident notifications")
def list_notifications(
    unread_only: bool = Query(default=False),
    severity: str | None = Query(default=None),
    incident_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return svc.list_notifications(
        unread_only=unread_only,
        severity=severity,
        incident_id=incident_id,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


@router.get("/notifications/summary", response_model=NotificationSummaryResponse, summary="Notification bell unread summary")
def notification_summary(
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
    svc: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    pending_apr = int(
        db.query(RecoveryApproval).filter(RecoveryApproval.status == "PENDING").count() or 0
    )
    return svc.summary(pending_approvals_count=pending_apr)


@router.post("/notifications/{notification_id}/acknowledge", response_model=NotificationItemDto, summary="Acknowledge alert (does not approve recovery or close incident)")
def acknowledge_notification(
    notification_id: int,
    principal: Principal = Depends(require_operator),
    svc: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    out = svc.acknowledge(notification_id, actor_id=principal.subject, actor_role=principal.role.value)
    if out is None:
        raise HTTPException(status_code=404, detail=f"Notification {notification_id} not found (or migration 0009 pending).")
    return out


@router.post("/notifications/retry-pending", response_model=RetryPendingResponse, summary="Retry bounded pending/failed notification deliveries")
def retry_pending(
    _: Principal = Depends(require_admin),
    svc: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return svc.retry_pending_deliveries()


@router.post("/notifications/escalate-critical", response_model=EscalateCriticalResponse, summary="Escalate unacknowledged critical alerts past SLA")
def escalate_critical(
    _: Principal = Depends(require_admin),
    svc: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return svc.escalate_unacknowledged_critical()


@router.get("/workflow/automation/status", response_model=AutomationStatusResponse, summary="Inspect server-side automation & emergency disable status")
def automation_status(
    _: Principal = Depends(require_viewer),
    cfg: Settings = Depends(get_settings),
) -> dict[str, Any]:
    actions = [x.strip() for x in cfg.standing_approved_low_risk_actions.split(",") if x.strip()]
    return {
        "execution_mode": "SIMULATION_ONLY",
        "auto_low_risk_simulation_enabled": get_automation_enabled(cfg.auto_low_risk_simulation_enabled),
        "standing_approved_low_risk_actions": actions,
        "email_mode": cfg.notification_email_mode,
        "escalation_minutes": cfg.notification_escalation_minutes,
        "max_retries": cfg.notification_max_retries,
    }


@router.post("/workflow/automation/toggle", response_model=AutomationStatusResponse, summary="Emergency enable/disable of low-risk automatic SIMULATION_ONLY workflow")
def automation_toggle(
    req: AutomationToggleRequest,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> dict[str, Any]:
    set_automation_enabled(req.enabled)
    AuditService(db).record(
        actor_id=principal.subject,
        actor_role=principal.role.value,
        event_type="AUTOMATION_TOGGLED",
        entity_type="workflow_policy",
        entity_id="auto_low_risk_simulation",
        outcome="ENABLED" if req.enabled else "DISABLED",
        metadata={"reason": req.reason},
    )
    db.commit()
    return automation_status(principal, cfg)


class OrchestrateSeverityDto(BaseModel):
    severity: str
    impact_score: float
    customer_impact: str
    reasons: list[str]
    requires_immediate_notification: bool
    requires_human_approval_floor: bool
    provenance: str


class OrchestrateRcaDto(BaseModel):
    analysis_id: str
    iteration_no: int
    analysis_status: str
    top_cause_category: str
    normalized_entropy: float


class OrchestrateRecommendationDto(BaseModel):
    action_id: int
    recommendation_uid: str
    action_code: str
    risk_level: str
    policy_decision: str
    approval_required: bool
    approval_id: int | None = None


class OrchestrateResponse(BaseModel):
    incident_id: int
    service_name: str
    execution_mode: str
    resolves_real_incident: bool
    severity_classification: OrchestrateSeverityDto
    notification: dict[str, Any] | None = None
    rca: OrchestrateRcaDto
    diagnostics: dict[str, Any] | None = None
    recommendation: OrchestrateRecommendationDto
    auto_simulation_decision: str
    execution: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None


@router.post("/workflow/incidents/{incident_id}/orchestrate", response_model=OrchestrateResponse, summary="Run coordinated Detect->Notify->RCA->Diagnostics->Recommend->AutoSim/Approval pipeline")
def orchestrate_incident(
    incident_id: int,
    req: OrchestrateRequest = OrchestrateRequest(),
    principal: Principal = Depends(require_operator),
    svc: IncidentWorkflowService = Depends(get_incident_workflow_service),
) -> dict[str, Any]:
    return svc.orchestrate(
        incident_id,
        principal=principal,
        run_diagnostics_if_uncertain=req.run_diagnostics_if_uncertain,
        max_hops=req.max_hops,
        simulation_scenario=req.simulation_scenario,
        service_down=req.service_down,
        affected_services_count=req.affected_services_count,
    )
