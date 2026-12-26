from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class RemediationStrategy(StrEnum):
    RECOMMENDATION_ONLY = "RECOMMENDATION_ONLY"
    RECOMMENDATION_WITH_APPROVAL = "RECOMMENDATION_WITH_APPROVAL"
    RECOMMENDATION_WITH_SAFETY = "RECOMMENDATION_WITH_SAFETY"
    FULL_PROGRESSIVE_SIMULATION = "FULL_PROGRESSIVE_SIMULATION"


@dataclass(frozen=True)
class RemediationMetricsSummary:
    strategy: str
    total_recommendations: int
    unsafe_rejection_rate: float | None
    simulation_success_rate: float | None
    verification_failure_rate: float | None
    rollback_rate: float | None
    escalation_rate: float | None
    provenance: str = "SIMULATION_ONLY_NOT_REAL_MTTR"


def summarize_remediation_metrics(
    *,
    strategy: RemediationStrategy = RemediationStrategy.FULL_PROGRESSIVE_SIMULATION,
    total_recommendations: int = 0,
    unsafe_attempted: int = 0,
    unsafe_rejected: int = 0,
    simulations_total: int = 0,
    simulations_succeeded: int = 0,
    verifications_failed: int = 0,
    rollbacks: int = 0,
    escalations: int = 0,
) -> RemediationMetricsSummary:
    return RemediationMetricsSummary(
        strategy=strategy.value,
        total_recommendations=total_recommendations,
        unsafe_rejection_rate=round(unsafe_rejected / unsafe_attempted, 4) if unsafe_attempted > 0 else None,
        simulation_success_rate=round(simulations_succeeded / simulations_total, 4) if simulations_total > 0 else None,
        verification_failure_rate=round(verifications_failed / simulations_total, 4) if simulations_total > 0 else None,
        rollback_rate=round(rollbacks / simulations_total, 4) if simulations_total > 0 else None,
        escalation_rate=round(escalations / total_recommendations, 4) if total_recommendations > 0 else None,
    )
