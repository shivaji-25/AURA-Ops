from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .entropy import shannon_entropy_bits, validate_probability_distribution
from .outcome_model import OutcomeLikelihoodModel


@dataclass(frozen=True)
class BeliefUpdateResult:
    posterior_beliefs: dict[str, float]
    entropy_before_bits: float
    entropy_after_bits: float
    entropy_delta_bits: float  # Positive = uncertainty reduced; negative = unexpected observation increased entropy!
    predictive_outcome_prob: float
    updated: bool
    note: str


def bayesian_belief_update(
    prior_beliefs: Mapping[str, float],
    probe_code: str,
    observed_outcome: str,
    likelihood_model: OutcomeLikelihoodModel,
) -> BeliefUpdateResult:
    """Apply Bayes rule P(c|E,q,o) ∝ P(o|c,q) * P(c|E) without double-counting prior evidence."""
    validate_probability_distribution(prior_beliefs)
    h_before = shannon_entropy_bits(prior_beliefs, validate=False)

    unnorm: dict[str, float] = {}
    for cand, prior_p in prior_beliefs.items():
        lk = likelihood_model.get_likelihoods(probe_code, cand)
        if lk is None:
            return BeliefUpdateResult(
                posterior_beliefs=dict(prior_beliefs),
                entropy_before_bits=round(h_before, 6),
                entropy_after_bits=round(h_before, 6),
                entropy_delta_bits=0.0,
                predictive_outcome_prob=0.0,
                updated=False,
                note="LIKELIHOOD_UNAVAILABLE: beliefs unchanged.",
            )
        unnorm[cand] = prior_p * lk.get(observed_outcome, 0.0)

    total = sum(unnorm.values())
    if total <= 1e-12:
        return BeliefUpdateResult(
            posterior_beliefs=dict(prior_beliefs),
            entropy_before_bits=round(h_before, 6),
            entropy_after_bits=round(h_before, 6),
            entropy_delta_bits=0.0,
            predictive_outcome_prob=0.0,
            updated=False,
            note=f"Zero-probability outcome '{observed_outcome}'; beliefs unchanged.",
        )

    post = {c: v / total for c, v in unnorm.items()}
    h_after = shannon_entropy_bits(post, validate=True)
    return BeliefUpdateResult(
        posterior_beliefs=post,
        entropy_before_bits=round(h_before, 6),
        entropy_after_bits=round(h_after, 6),
        entropy_delta_bits=round(h_before - h_after, 6),
        predictive_outcome_prob=round(total, 6),
        updated=True,
        note="Bayesian update applied.",
    )
