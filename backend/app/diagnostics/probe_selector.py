from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Mapping

from .cost_estimator import DiagnosticCostEstimator
from .eligibility import check_probe_eligibility
from .information_gain import compute_expected_information_gain
from .outcome_model import OutcomeLikelihoodModel
from .probe_base import ProbeDefinition
from .probe_registry import ProbeRegistry


@dataclass(frozen=True)
class ProbeUtilityRecord:
    probe_code: str
    probe_name: str
    probe_kind: str
    eligible: bool
    exclusion_reason: str | None
    expected_information_gain: float | None
    expected_posterior_entropy: float | None
    estimated_cost: float
    utility: float | None
    likelihood_version: str
    cost_version: str


@dataclass(frozen=True)
class ProbeSelectionDecision:
    status: str  # "SELECTED" | "NO_ELIGIBLE_PROBE" | "NO_INFORMATIVE_PROBE"
    strategy: str
    selected_probe_code: str | None
    candidates: list[ProbeUtilityRecord]


class ProbeSelector:
    """Selects safe, cost-aware diagnostic probes via Utility(q) = IG(q) / Cost(q)."""

    def __init__(
        self,
        *,
        registry: ProbeRegistry | None = None,
        likelihood_model: OutcomeLikelihoodModel | None = None,
        cost_estimator: DiagnosticCostEstimator | None = None,
        min_information_gain: float = 0.01,
    ) -> None:
        self.registry = registry or ProbeRegistry()
        self.likelihood_model = likelihood_model or OutcomeLikelihoodModel()
        self.cost_estimator = cost_estimator or DiagnosticCostEstimator()
        self.min_information_gain = min_information_gain

    def evaluate_all(
        self,
        *,
        prior_beliefs: Mapping[str, float],
        target_service: str,
        actor_role: str = "OPERATOR",
        budget_remaining: float = 10.0,
        already_executed_codes: set[str] | None = None,
        in_cooldown_codes: set[str] | None = None,
        available_sources: set[str] | None = None,
        remaining_time_sec: float = 30.0,
    ) -> list[ProbeUtilityRecord]:
        executed = already_executed_codes or set()
        cooldown = in_cooldown_codes or set()
        sources = available_sources if available_sources is not None else {"PROMETHEUS", "LOKI", "TEMPO", "HTTP_HEALTH"}

        records: list[ProbeUtilityRecord] = []
        for probe in self.registry.list_all():
            cost = self.cost_estimator.estimate_cost(probe)
            elig = check_probe_eligibility(
                probe,
                target_service=target_service,
                actor_role=actor_role,
                budget_remaining=budget_remaining,
                already_executed_codes=executed,
                in_cooldown_codes=cooldown,
                available_sources=sources,
                remaining_time_sec=remaining_time_sec,
            )
            if not elig.eligible:
                records.append(
                    ProbeUtilityRecord(
                        probe_code=probe.probe_code,
                        probe_name=probe.name,
                        probe_kind=probe.probe_kind,
                        eligible=False,
                        exclusion_reason=elig.exclusion_reason,
                        expected_information_gain=None,
                        expected_posterior_entropy=None,
                        estimated_cost=cost,
                        utility=None,
                        likelihood_version=self.likelihood_model.version,
                        cost_version=self.cost_estimator.version,
                    )
                )
                continue

            ig_res = compute_expected_information_gain(prior_beliefs, probe.probe_code, self.likelihood_model)
            if ig_res.status != "OK" or ig_res.expected_information_gain_bits is None:
                records.append(
                    ProbeUtilityRecord(
                        probe_code=probe.probe_code,
                        probe_name=probe.name,
                        probe_kind=probe.probe_kind,
                        eligible=False,
                        exclusion_reason="LIKELIHOOD_UNAVAILABLE",
                        expected_information_gain=None,
                        expected_posterior_entropy=None,
                        estimated_cost=cost,
                        utility=None,
                        likelihood_version=self.likelihood_model.version,
                        cost_version=self.cost_estimator.version,
                    )
                )
                continue

            utility = round(ig_res.expected_information_gain_bits / cost, 6)
            records.append(
                ProbeUtilityRecord(
                    probe_code=probe.probe_code,
                    probe_name=probe.name,
                    probe_kind=probe.probe_kind,
                    eligible=True,
                    exclusion_reason=None,
                    expected_information_gain=ig_res.expected_information_gain_bits,
                    expected_posterior_entropy=ig_res.expected_posterior_entropy_bits,
                    estimated_cost=cost,
                    utility=utility,
                    likelihood_version=self.likelihood_model.version,
                    cost_version=self.cost_estimator.version,
                )
            )

        # Deterministic ranking: eligible first, utility desc, cost asc, code asc
        records.sort(
            key=lambda r: (
                0 if r.eligible else 1,
                -(r.utility if r.utility is not None else -1.0),
                r.estimated_cost,
                r.probe_code,
            )
        )
        return records

    def select_next(
        self,
        *,
        prior_beliefs: Mapping[str, float],
        target_service: str,
        strategy: str = "IG_OVER_COST",
        random_seed: int = 42,
        actor_role: str = "OPERATOR",
        budget_remaining: float = 10.0,
        already_executed_codes: set[str] | None = None,
        in_cooldown_codes: set[str] | None = None,
        available_sources: set[str] | None = None,
        remaining_time_sec: float = 30.0,
    ) -> ProbeSelectionDecision:
        records = self.evaluate_all(
            prior_beliefs=prior_beliefs,
            target_service=target_service,
            actor_role=actor_role,
            budget_remaining=budget_remaining,
            already_executed_codes=already_executed_codes,
            in_cooldown_codes=in_cooldown_codes,
            available_sources=available_sources,
            remaining_time_sec=remaining_time_sec,
        )
        eligible = [r for r in records if r.eligible]
        if not eligible:
            return ProbeSelectionDecision("NO_ELIGIBLE_PROBE", strategy, None, records)

        if strategy == "FIXED_ORDER":
            chosen = sorted(eligible, key=lambda r: r.probe_code)[0]
        elif strategy == "RANDOM":
            chosen = random.Random(random_seed).choice(eligible)
        elif strategy == "COST_ONLY":
            chosen = sorted(eligible, key=lambda r: (r.estimated_cost, r.probe_code))[0]
        elif strategy == "IG_ONLY":
            chosen = sorted(eligible, key=lambda r: (-(r.expected_information_gain or 0.0), r.probe_code))[0]
            if (chosen.expected_information_gain or 0.0) < self.min_information_gain:
                return ProbeSelectionDecision("NO_INFORMATIVE_PROBE", strategy, None, records)
        else:
            chosen = eligible[0]
            if (chosen.expected_information_gain or 0.0) < self.min_information_gain:
                return ProbeSelectionDecision("NO_INFORMATIVE_PROBE", strategy, None, records)

        return ProbeSelectionDecision("SELECTED", strategy, chosen.probe_code, records)
