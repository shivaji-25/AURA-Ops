from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

PROB_TOLERANCE = 1e-6


@dataclass(frozen=True)
class UncertaintySummary:
    entropy_bits: float
    max_entropy_bits: float
    normalized_entropy: float
    top_candidate: str | None
    top_belief: float
    top_two_margin: float
    candidate_count: int
    evidence_coverage: float


def validate_probability_distribution(dist: Mapping[str, float], *, tol: float = PROB_TOLERANCE) -> None:
    if not dist:
        raise ValueError("Probability distribution cannot be empty.")
    total = 0.0
    for k, p in dist.items():
        if math.isnan(p) or math.isinf(p) or p < -tol or p > 1.0 + tol:
            raise ValueError(f"Invalid probability {p} for candidate '{k}'.")
        total += max(0.0, p)
    if abs(total - 1.0) > tol:
        raise ValueError(f"Probabilities must sum to 1.0 (got {total:.8f}).")


def shannon_entropy_bits(dist: Mapping[str, float], *, validate: bool = True) -> float:
    """Compute Shannon entropy H(C|E) = -sum(p_i * log2(p_i)) with 0 log 0 = 0."""
    if not dist:
        return 0.0
    if validate:
        validate_probability_distribution(dist)
    h = 0.0
    for p in dist.values():
        if p > 0.0:
            h -= p * math.log2(p)
    return max(0.0, h)


def summarize_uncertainty(
    dist: Mapping[str, float],
    *,
    evidence_coverage: float = 0.0,
) -> UncertaintySummary:
    n = len(dist)
    if n == 0:
        return UncertaintySummary(0.0, 0.0, 0.0, None, 0.0, 0.0, 0, evidence_coverage)
    if n == 1:
        k, p = next(iter(dist.items()))
        return UncertaintySummary(0.0, 0.0, 0.0, k, float(p), float(p), 1, evidence_coverage)

    h = shannon_entropy_bits(dist, validate=True)
    max_h = math.log2(n)
    norm_h = min(1.0, max(0.0, h / max_h)) if max_h > 0.0 else 0.0
    ordered = sorted(dist.items(), key=lambda x: (-x[1], x[0]))
    top_k, top_p = ordered[0]
    second_p = ordered[1][1]
    return UncertaintySummary(
        entropy_bits=round(h, 6),
        max_entropy_bits=round(max_h, 6),
        normalized_entropy=round(norm_h, 6),
        top_candidate=top_k,
        top_belief=round(float(top_p), 6),
        top_two_margin=round(float(top_p - second_p), 6),
        candidate_count=n,
        evidence_coverage=round(evidence_coverage, 4),
    )
