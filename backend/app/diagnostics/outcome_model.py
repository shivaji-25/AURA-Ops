from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .entropy import validate_probability_distribution

# Cold-start EXPERT_PRIOR likelihood tables P(outcome | cause_category, probe).
# Explicitly labeled EXPERT_PRIOR (NOT empirically calibrated!) until Phase 11/12 fault data arrives.
COLD_START_OUTCOME_TABLES: dict[str, dict[str, dict[str, float]]] = {
    "probe_hikari_pool": {
        "DB_POOL_EXHAUSTION": {"NORMAL": 0.05, "ELEVATED": 0.25, "CRITICAL": 0.65, "INCONCLUSIVE": 0.05},
        "SLOW_DATABASE": {"NORMAL": 0.20, "ELEVATED": 0.45, "CRITICAL": 0.25, "INCONCLUSIVE": 0.10},
        "DEFAULT": {"NORMAL": 0.80, "ELEVATED": 0.12, "CRITICAL": 0.03, "INCONCLUSIVE": 0.05},
    },
    "probe_jvm_resources": {
        "CPU_SATURATION": {"NORMAL": 0.05, "ELEVATED": 0.25, "CRITICAL": 0.65, "INCONCLUSIVE": 0.05},
        "MEMORY_PRESSURE": {"NORMAL": 0.10, "ELEVATED": 0.40, "CRITICAL": 0.45, "INCONCLUSIVE": 0.05},
        "EXCESSIVE_LOAD": {"NORMAL": 0.20, "ELEVATED": 0.50, "CRITICAL": 0.25, "INCONCLUSIVE": 0.05},
        "DEFAULT": {"NORMAL": 0.80, "ELEVATED": 0.12, "CRITICAL": 0.03, "INCONCLUSIVE": 0.05},
    },
    "probe_http_error_dist": {
        "APP_EXCEPTION": {"NORMAL": 0.10, "ELEVATED": 0.35, "CRITICAL": 0.50, "INCONCLUSIVE": 0.05},
        "DEPENDENCY_FAILURE": {"NORMAL": 0.15, "ELEVATED": 0.40, "CRITICAL": 0.40, "INCONCLUSIVE": 0.05},
        "DEFAULT": {"NORMAL": 0.82, "ELEVATED": 0.10, "CRITICAL": 0.03, "INCONCLUSIVE": 0.05},
    },
    "probe_exception_logs": {
        "APP_EXCEPTION": {"NORMAL": 0.05, "ELEVATED": 0.35, "CRITICAL": 0.55, "INCONCLUSIVE": 0.05},
        "DB_POOL_EXHAUSTION": {"NORMAL": 0.15, "ELEVATED": 0.45, "CRITICAL": 0.35, "INCONCLUSIVE": 0.05},
        "DEPENDENCY_FAILURE": {"NORMAL": 0.15, "ELEVATED": 0.45, "CRITICAL": 0.35, "INCONCLUSIVE": 0.05},
        "NETWORK_DELAY": {"NORMAL": 0.25, "ELEVATED": 0.45, "CRITICAL": 0.20, "INCONCLUSIVE": 0.10},
        "DEFAULT": {"NORMAL": 0.80, "ELEVATED": 0.10, "CRITICAL": 0.02, "INCONCLUSIVE": 0.08},
    },
    "probe_detailed_traces": {
        "DOWNSTREAM_LATENCY": {"NORMAL": 0.08, "ELEVATED": 0.42, "CRITICAL": 0.45, "INCONCLUSIVE": 0.05},
        "SLOW_DATABASE": {"NORMAL": 0.10, "ELEVATED": 0.40, "CRITICAL": 0.45, "INCONCLUSIVE": 0.05},
        "NETWORK_DELAY": {"NORMAL": 0.15, "ELEVATED": 0.45, "CRITICAL": 0.30, "INCONCLUSIVE": 0.10},
        "DEPENDENCY_FAILURE": {"NORMAL": 0.15, "ELEVATED": 0.35, "CRITICAL": 0.45, "INCONCLUSIVE": 0.05},
        "DEFAULT": {"NORMAL": 0.78, "ELEVATED": 0.12, "CRITICAL": 0.02, "INCONCLUSIVE": 0.08},
    },
    "probe_service_health": {
        "SERVICE_UNAVAILABLE": {"NORMAL": 0.02, "ELEVATED": 0.10, "CRITICAL": 0.85, "INCONCLUSIVE": 0.03},
        "DEPENDENCY_FAILURE": {"NORMAL": 0.35, "ELEVATED": 0.30, "CRITICAL": 0.30, "INCONCLUSIVE": 0.05},
        "DEFAULT": {"NORMAL": 0.90, "ELEVATED": 0.05, "CRITICAL": 0.01, "INCONCLUSIVE": 0.04},
    },
}


@dataclass(frozen=True)
class OutcomeLikelihoodModel:
    version: str = "likelihood-expert-v1.0"
    provenance: str = "EXPERT_PRIOR"  # Never falsely claimed as EMPIRICAL!
    tables: Mapping[str, Mapping[str, Mapping[str, float]]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.tables is None:
            object.__setattr__(self, "tables", COLD_START_OUTCOME_TABLES)

    def get_likelihoods(self, probe_code: str, candidate_code: str) -> dict[str, float] | None:
        """Return P(outcome | candidate, probe) or None if LIKELIHOOD_UNAVAILABLE."""
        probe_tbl = self.tables.get(probe_code)
        if probe_tbl is None:
            return None
        category = candidate_code.split(":", 1)[0]
        dist = probe_tbl.get(category) or probe_tbl.get("DEFAULT")
        if dist is None:
            return None
        validate_probability_distribution(dist)
        return dict(dist)
