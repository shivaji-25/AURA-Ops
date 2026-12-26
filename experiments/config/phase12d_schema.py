from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


PHASE12D_CONFIG_VERSION = "exp-phase12d-v1.0"


class ExecutionMode(StrEnum):
    LIVE_ISOLATED = "LIVE_ISOLATED"
    LIVE_DEVELOPMENT = "LIVE_DEVELOPMENT"
    TELEMETRY_REPLAY = "TELEMETRY_REPLAY"
    FIXTURE_BASED = "FIXTURE_BASED"
    SIMULATED = "SIMULATED"
    BLOCKED = "BLOCKED"
    UNSUPPORTED = "UNSUPPORTED"


class ExperimentScenarioInput(BaseModel):
    """Label-free input passed into the prediction pipeline.

    Intentionally forbids any `ground_truth_*` fields (`extra="forbid"`) so
    inference modules cannot accidentally access evaluation labels.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: str
    name: str
    target_service: str
    affected_services: list[str]
    execution_mode: ExecutionMode
    random_seed: int = 42
    max_duration_sec: int = Field(default=60, ge=1, le=300)
    max_requests: int = Field(default=30, ge=1, le=200)
    min_free_ram_mb: int = Field(default=256, ge=64)
    incident_started_at: datetime
    preconditions: list[str] = Field(default_factory=list)
    abort_conditions: list[str] = Field(default_factory=list)
    cleanup_procedure: str = ""
    restoration_checks: list[str] = Field(default_factory=list)
    severity: str = "HIGH"
    incident_source: str = "AUTO_DETECTED"
    is_destructive: bool = False

    @field_validator("is_destructive")
    @classmethod
    def _reject_destructive(cls, value: bool) -> bool:
        if value:
            raise ValueError("Destructive scenarios are strictly forbidden in Phase 12D.")
        return value


class Phase12DDatasetRecord(BaseModel):
    """Research-ready record matching all 26 required Phase 12D dataset fields.

    Unavailable measurements MUST remain `None` (never fabricated zeros).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    experiment_id: str
    scenario_id: str
    execution_mode: ExecutionMode
    random_seed: int
    timestamp_utc: str
    target_service: str
    # Post-hoc evaluation fields (populated ONLY after prediction completes)
    ground_truth_fault: str
    ground_truth_service: str
    # Detection outputs
    detection_result: dict[str, Any]
    detection_latency_ms: float | None = None
    # RCA outputs (ranker-v1.1 + ranker-v1.0 comparison)
    predicted_root_cause: str | None = None
    predicted_service: str | None = None
    ground_truth_rank: float | None = None
    rca_latency_ms: float | None = None
    # Active diagnostics outputs
    initial_entropy: float | None = None
    final_entropy: float | None = None
    entropy_reduction: float | None = None
    selected_probes: list[str] = Field(default_factory=list)
    probe_count: int = 0
    estimated_cost: float | None = None
    measured_overhead: dict[str, Any] | None = None
    # Behavioral / remediation / restoration
    behavioral_status: str | None = None
    simulated_recovery_status: str | None = None
    restoration_status: str
    evidence_references: list[str] = Field(default_factory=list)
    configuration_version: str = PHASE12D_CONFIG_VERSION
    # Supplemental structured diagnostics for Phase 12E transparency
    details: dict[str, Any] = Field(default_factory=dict)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()
