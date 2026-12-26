from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .entropy import shannon_entropy_bits, validate_probability_distribution
from .outcome_model import OutcomeLikelihoodModel


@dataclass(frozen=True)
class InformationGainResult:
    probe_code: str
    status: str  # "OK" | "LIKELIHOOD_UNAVAILABLE"
    entropy_before_bits: float
    expected_posterior_entropy_bits: float | None
    expected_information_gain_bits: float | None
    outcome_probabilities: dict[str, float]
    posterior_entropies: dict[str, float]
    likelihood_version: str


def compute_expected_information_gain(
    prior_beliefs: Mapping[str, float],
    probe_code: str,
    likelihood_model: OutcomeLikelihoodModel,
) -> InformationGainResult:
    """Compute IG(q) = H(C|E) - sum_o P(o|E,q) * H(C|E,q,o) cleanly with full validation."""
    validate_probability_distribution(prior_beliefs)
    h_before = shannon_entropy_bits(prior_beliefs, validate=False)

    # Collect P(o | c, q) for every candidate
    per_cand_likelihoods: dict[str, dict[str, float]] = {}
    outcomes: set[str] = set()
    for cand in prior_beliefs:
        lk = likelihood_model.get_likelihoods(probe_code, cand)
        if lk is None:
            return InformationGainResult(
                probe_code=probe_code,
                status="LIKELIHOOD_UNAVAILABLE",
                entropy_before_bits=round(h_before, 6),
                expected_posterior_entropy_bits=None,
                expected_information_gain_bits=None,
                outcome_probabilities={},
                posterior_entropies={},
                likelihood_version=likelihood_model.version,
            )
        per_cand_likelihoods[cand] = lk
        outcomes.update(lk.keys())

    # Predictive outcome distribution P(o | E, q) = sum_c P(o|c,q) * P(c|E)
    p_outcomes: dict[str, float] = {}
    posterior_entropies: dict[str, float] = {}
    expected_h = 0.0

    for o in sorted(outcomes):
        p_o = sum(per_cand_likelihoods[c].get(o, 0.0) * p_c for c, p_c in prior_beliefs.items())
        if p_o <= 1e-12:
            p_outcomes[o] = 0.0
            continue
        p_outcomes[o] = round(p_o, 6)
        post = {c: (per_cand_likelihoods[c].get(o, 0.0) * p_c) / p_o for c, p_c in prior_beliefs.items()}
        h_post = shannon_entropy_bits(post, validate=True)
        posterior_entropies[o] = round(h_post, 6)
        expected_h += p_o * h_post

    # Clamp tiny floating-point negatives (e.g., -1e-15) to 0.0 for coherent distributions
    ig = h_before - expected_h
    if -1e-9 <= ig < 0.0:
        ig = 0.0
    elif ig < -1e-9:
        raise ValueError(f"Inconsistent EIG calculation for probe '{probe_code}': IG={ig}")

    return InformationGainResult(
        probe_code=probe_code,
        status="OK",
        entropy_before_bits=round(h_before, 6),
        expected_posterior_entropy_bits=round(max(0.0, expected_h), 6),
        expected_information_gain_bits=round(ig, 6),
        outcome_probabilities=p_outcomes,
        posterior_entropies=posterior_entropies,
        likelihood_version=likelihood_model.version,
    )
