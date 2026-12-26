from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import ensure_utc_iso

StrategyType = Literal["IG_OVER_COST", "IG_ONLY", "COST_ONLY", "FIXED_ORDER", "RANDOM"]


class DiagnosticRunRequest(BaseModel):
    strategy: StrategyType = "IG_OVER_COST"
    max_probes: int = Field(default=3, ge=1, le=6)
    max_cost_budget: float = Field(default=6.0, gt=0.0, le=30.0)
    min_information_gain: float = Field(default=0.01, ge=0.0, le=5.0)
    temperature: float = Field(default=1.0, gt=0.0, le=20.0)
    random_seed: int = 42


class ProbeExecutionDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    execution_id: int
    incident_id: int
    evidence_id: int | None
    probe_code: str
    target_service: str
    selection_policy: str
    expected_ig_bits: Decimal | None
    estimated_cost: Decimal
    measured_cost: Decimal | None
    utility_score: Decimal | None
    entropy_before_bits: Decimal
    entropy_after_bits: Decimal
    outcome_label: str
    exec_status: str
    duration_ms: Decimal
    volume_bytes: int
    summary_redacted: str
    alternatives_json: list[dict[str, Any]]
    likelihood_version: str
    cost_version: str
    executed_by: str
    executed_at: datetime

    @field_validator("executed_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class DiagnosticSessionDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: str
    incident_id: int
    rca_analysis_id: str | None
    strategy: str
    status: str
    stopping_reason: str | None
    belief_provenance: str
    initial_entropy_bits: Decimal
    final_entropy_bits: Decimal
    entropy_reduction_bits: Decimal
    probes_executed: int
    total_cost_spent: Decimal
    initial_beliefs_json: dict[str, float]
    final_beliefs_json: dict[str, float]
    created_by: str
    started_at: datetime
    finished_at: datetime | None

    @field_validator("started_at", "finished_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class DiagnosticSessionFullResponse(BaseModel):
    session: DiagnosticSessionDto
    executions: list[ProbeExecutionDto]
