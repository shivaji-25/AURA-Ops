from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Mapping


class BeliefProvenance(StrEnum):
    PRIOR_BASED = "PRIOR_BASED"
    HEURISTIC = "HEURISTIC"
    EMPIRICALLY_ESTIMATED = "EMPIRICALLY_ESTIMATED"
    CALIBRATED = "CALIBRATED"


@dataclass(frozen=True)
class BeliefDistribution:
    """Mutually exclusive single-primary-cause belief distribution over RCA candidates.

    NOTE: Cold-start softmax / uniform distributions are UNCALIBRATED heuristic beliefs,
    NOT experimentally calibrated probabilities. Multi-root-cause incidents require joint modeling.
    """

    beliefs: dict[str, float]
    provenance: BeliefProvenance
    method: str
    temperature: float | None = None
    total_mass: float = 1.0


def normalize_distribution(weights: Mapping[str, float]) -> dict[str, float]:
    if not weights:
        return {}
    cleaned: dict[str, float] = {}
    for k, v in weights.items():
        if math.isnan(v) or math.isinf(v) or v < 0.0:
            raise ValueError(f"Invalid probability/weight for '{k}': {v}")
        cleaned[k] = float(v)
    total = sum(cleaned.values())
    if total <= 0.0:
        u = 1.0 / len(cleaned)
        return {k: u for k in cleaned}
    return {k: v / total for k, v in cleaned.items()}


def estimate_beliefs_from_scores(
    candidate_scores: Mapping[str, float],
    *,
    method: str = "softmax",
    temperature: float = 1.0,
    include_unknown_prior: float = 0.0,
) -> BeliefDistribution:
    """Convert heuristic RCA ranking scores into an uncalibrated belief distribution.

    - ``method="uniform"`` returns PRIOR_BASED uniform beliefs.
    - ``method="softmax"`` applies numerically stable temperature-scaled softmax (HEURISTIC).
    """
    if temperature <= 0.0:
        raise ValueError("temperature must be > 0")
    if not candidate_scores:
        return BeliefDistribution(beliefs={}, provenance=BeliefProvenance.PRIOR_BASED, method=method, temperature=temperature, total_mass=0.0)

    keys = list(candidate_scores.keys())
    if len(keys) == 1:
        return BeliefDistribution(
            beliefs={keys[0]: 1.0},
            provenance=BeliefProvenance.PRIOR_BASED,
            method="singleton",
            temperature=temperature,
            total_mass=1.0,
        )

    if method == "uniform":
        u = 1.0 / len(keys)
        return BeliefDistribution(
            beliefs={k: u for k in keys},
            provenance=BeliefProvenance.PRIOR_BASED,
            method="uniform",
            temperature=None,
            total_mass=1.0,
        )

    # Numerically stable softmax (handles negative, equal, and large scores safely)
    scaled = [float(candidate_scores[k]) / temperature for k in keys]
    max_s = max(scaled)
    exps = [math.exp(max(-700.0, min(700.0, s - max_s))) for s in scaled]
    total = sum(exps)
    probs = {k: e / total for k, e in zip(keys, exps)}

    if include_unknown_prior > 0.0 and not any(k.startswith("UNKNOWN_CAUSE") for k in keys):
        keep = max(0.0, min(1.0, 1.0 - include_unknown_prior))
        probs = {k: v * keep for k, v in probs.items()}
        probs["UNKNOWN_CAUSE:system"] = include_unknown_prior

    # If all scores are identical, label clearly as PRIOR_BASED
    provenance = (
        BeliefProvenance.PRIOR_BASED
        if len({round(float(v), 9) for v in candidate_scores.values()}) == 1
        else BeliefProvenance.HEURISTIC
    )
    return BeliefDistribution(
        beliefs=probs,
        provenance=provenance,
        method="softmax_uncalibrated",
        temperature=temperature,
        total_mass=sum(probs.values()),
    )
