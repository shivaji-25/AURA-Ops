from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StoppingConfig:
    target_normalized_entropy: float = 0.25
    target_top_belief: float = 0.80
    max_probes: int = 5
    max_cost_budget: float = 8.0
    max_elapsed_sec: float = 30.0
    min_information_gain: float = 0.01


@dataclass(frozen=True)
class StoppingDecision:
    should_stop: bool
    reason: str | None = None


def evaluate_stopping_policy(
    config: StoppingConfig,
    *,
    normalized_entropy: float,
    top_belief: float,
    probes_executed: int,
    cost_spent: float,
    elapsed_sec: float,
    candidate_count: int,
    selection_status: str | None = None,
) -> StoppingDecision:
    """Evaluate conservative diagnostic stopping conditions (never forces certainty!)."""
    if candidate_count <= 0:
        return StoppingDecision(True, "NO_CANDIDATES")
    if candidate_count == 1:
        return StoppingDecision(True, "SINGLE_CANDIDATE_REMAINING_UNVERIFIED")
    if top_belief >= config.target_top_belief and normalized_entropy <= config.target_normalized_entropy:
        return StoppingDecision(True, "CONFIDENCE_AND_ENTROPY_TARGET_MET")
    if probes_executed >= config.max_probes:
        return StoppingDecision(True, "MAX_PROBES_REACHED")
    if cost_spent >= config.max_cost_budget:
        return StoppingDecision(True, "COST_BUDGET_EXHAUSTED")
    if elapsed_sec >= config.max_elapsed_sec:
        return StoppingDecision(True, "TIME_BUDGET_EXHAUSTED")
    if selection_status == "NO_ELIGIBLE_PROBE":
        return StoppingDecision(True, "NO_ELIGIBLE_PROBE")
    if selection_status == "NO_INFORMATIVE_PROBE":
        return StoppingDecision(True, "MIN_INFORMATION_GAIN_NOT_MET")
    return StoppingDecision(False, None)
