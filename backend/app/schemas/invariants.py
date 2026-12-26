from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class InvariantDefDto(BaseModel):
    invariant_code: str
    phase0_alias: str
    name: str
    description: str
    category: str
    primary_service: str
    related_services: list[str]
    workflow: str
    availability: str
    severity: str
    source_file_ref: str
    evaluation_window_sec: int
    grace_period_sec: int
    is_baseline_known_defect: bool
    baseline_note: str | None = None
    ambiguous_note: str | None = None
    is_enabled: bool
    version: int
    required_evidence_sources: list[str]
    conditions: list[dict[str, Any]]


class InvariantEvaluateRequest(BaseModel):
    """Optional observation override for controlled fixture/replay evaluation (no executable code)."""

    workflow_ref: str | None = Field(default=None, max_length=128)
    data: dict[str, Any] | None = None
    http_status: int | None = Field(default=None, ge=100, le=599)
    infrastructure_status: str = Field(default="UNKNOWN", pattern="^(NORMAL|DEGRADED|UNKNOWN)$")
    source_type: str = Field(default="FIXTURE", pattern="^(LIVE_API|LOG|TRACE|RO_DB_VIEW|FIXTURE)$")
    is_pending: bool = False
    event_age_sec: float = Field(default=0.0, ge=0.0)
    duplicate_key: str | None = Field(default=None, max_length=128)


class InvariantEvaluationDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evaluation_id: int
    evaluation_uid: str
    invariant_code: str
    invariant_version: int
    service_name: str
    incident_id: int | None
    anomaly_id: int | None
    evidence_id: int | None
    workflow: str
    workflow_ref: str | None
    status: str
    anomaly_kind: str | None
    severity: str
    expected_condition: str
    observed_summary: str
    explanation: str
    data_quality: str
    evidence_refs_json: list[Any]
    violation_count: int
    http_status: int | None
    infrastructure_status: str
    source_type: str
    trigger_source: str
    duration_ms: Decimal
    evaluated_at: datetime


class InvariantSummaryResponse(BaseModel):
    total_registered: int
    live_executable: int
    partial_live_api: int
    requires_ro_db_approval: int
    ro_evidence_enabled: bool = False
    live_conclusive_count: int = 0
    conclusive_coverage_pct: float = 0.0
    total_evaluations: int
    passed: int
    failed: int
    insufficient_evidence: int
    not_evaluated: int
