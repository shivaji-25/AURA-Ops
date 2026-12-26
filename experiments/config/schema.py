from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class ScenarioClassification(StrEnum):
    LIVE_ISOLATED = "LIVE_ISOLATED"
    FIXTURE_BASED = "FIXTURE_BASED"
    SIMULATED = "SIMULATED"
    BLOCKED = "BLOCKED"
    NOT_SUPPORTED = "NOT_SUPPORTED"


@dataclass(frozen=True)
class ResourceLimits:
    max_duration_sec: int = 60
    max_requests: int = 30
    max_concurrent_workers: int = 1
    min_free_ram_mb: int = 64  # Abort guard for constrained laptops

    def validate(self) -> None:
        if self.max_duration_sec <= 0 or self.max_duration_sec > 300:
            raise ValueError("max_duration_sec must be between 1 and 300.")
        if self.max_requests <= 0 or self.max_requests > 200:
            raise ValueError("max_requests must be between 1 and 200.")
        if self.max_concurrent_workers != 1:
            raise ValueError("Only single-worker bounded execution is permitted in Phase 11.")


@dataclass(frozen=True)
class ExperimentScenario:
    """Validated, declarative experiment scenario (NO arbitrary shell commands)."""

    scenario_id: str
    name: str
    description: str
    target_service: str
    ground_truth_fault: str
    classification: ScenarioClassification
    expected_observation: str
    preconditions: tuple[str, ...]
    cleanup_procedure: str
    abort_conditions: tuple[str, ...]
    limits: ResourceLimits = field(default_factory=ResourceLimits)
    is_destructive: bool = False

    def validate(self) -> None:
        if not self.scenario_id.startswith("F") or len(self.scenario_id) != 3:
            raise ValueError(f"Invalid scenario_id '{self.scenario_id}'.")
        if self.is_destructive:
            raise ValueError(f"Destructive scenario '{self.scenario_id}' is strictly prohibited in Phase 11.")
        self.limits.validate()


@dataclass(frozen=True)
class ExperimentResultRecord:
    """Structured reproducible record exported to JSON and CSV (UTC timestamps)."""

    experiment_id: str
    scenario_id: str
    run_id: str
    random_seed: int
    classification: str
    target_service: str
    ground_truth_fault: str
    dataset_group: str  # "NORMAL_CONTROL" | "FAULT_EXPERIMENT" | "BEHAVIORAL_FIXTURE" | "REMEDIATION_SIMULATION"
    started_at_utc: str
    finished_at_utc: str
    duration_ms: float
    detector_results: dict[str, Any]
    rca_top_candidate: str | None
    rca_ground_truth_rank: int | None
    initial_entropy_bits: float | None
    final_entropy_bits: float | None
    entropy_reduction_bits: float | None
    probes_selected: list[str]
    behavioral_status: str | None
    simulation_outcome: str | None
    restoration_status: str
    provenance: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()
