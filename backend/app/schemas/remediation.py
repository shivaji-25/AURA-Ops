from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RecommendRequest(BaseModel):
    target_service: str | None = Field(default=None, max_length=64)
    top_cause_category: str | None = Field(default=None, max_length=64)
    evidence_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    normalized_entropy: float | None = Field(default=None, ge=0.0, le=1.0)
    approval_ttl_minutes: int = Field(default=30, ge=1, le=240)


class ApprovalDecisionRequest(BaseModel):
    rationale: str = Field(default="Reviewed by approver.", max_length=500)


class SimulateRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, max_length=128)
    scenario: str = Field(
        default="SIMULATED_SUCCESS",
        pattern="^(SIMULATED_SUCCESS|SIMULATED_FAILURE|SIMULATED_TIMEOUT|SIMULATED_PARTIAL_RECOVERY|SIMULATED_NO_IMPROVEMENT|SIMULATED_INCONCLUSIVE)$",
    )
    simulate_rollback_failure: bool = False


class RemediationActionDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action_id: int
    recommendation_uid: str
    incident_id: int
    rca_analysis_id: str | None
    action_code: str
    target_service_name: str
    execution_mode: str
    status: str
    risk_level: str
    risk_score: Decimal
    risk_factors_json: dict[str, Any]
    blast_radius_status: str
    blast_radius_json: dict[str, Any]
    policy_decision: str
    policy_version: str
    policy_reason: str
    approval_required: bool
    explanation: str
    supporting_evidence_json: list[Any]
    required_additional_evidence_json: list[Any]
    created_by: str
    created_at: datetime


class RecoveryApprovalDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    approval_id: int
    approval_uid: str
    action_id: int
    incident_id: int
    status: str
    policy_version: str
    requested_by: str
    decided_by: str | None
    rationale: str | None
    expires_at: datetime
    decided_at: datetime | None
    created_at: datetime


class RecoveryExecutionDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rec_execution_id: int
    execution_uid: str
    idempotency_key: str
    action_id: int
    incident_id: int
    execution_mode: str
    scenario: str
    status: str
    rollback_outcome: str
    duration_ms: Decimal
    simulated_post_state_json: dict[str, Any]
    result_summary: str
    executed_by: str
    started_at: datetime
    finished_at: datetime


class RecoveryVerificationDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    verification_id: int
    rec_execution_id: int
    status: str
    observation_kind: str
    health_check_passed: bool | None
    metrics_stable: bool | None
    invariants_passed: bool | None
    details_json: dict[str, Any]
    summary: str
    verified_by: str
    verified_at: datetime
