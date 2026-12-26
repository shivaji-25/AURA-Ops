from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from backend.app.diagnostics.belief_estimator import estimate_beliefs_from_scores
from backend.app.diagnostics.belief_updater import bayesian_belief_update
from backend.app.diagnostics.cost_estimator import DiagnosticCostEstimator
from backend.app.diagnostics.entropy import shannon_entropy_bits, summarize_uncertainty
from backend.app.diagnostics.outcome_model import OutcomeLikelihoodModel
from backend.app.diagnostics.probe_executor import ReadOnlyProbeExecutor
from backend.app.diagnostics.probe_registry import ProbeRegistry
from backend.app.diagnostics.probe_selector import ProbeSelector
from backend.app.diagnostics.stopping_policy import StoppingConfig, evaluate_stopping_policy
from backend.app.rca.ranking_engine import RankedCandidate
from experiments.adapters.telemetry_adapter import AdapterBundle


@dataclass(frozen=True)
class ActiveDiagnosisOutput:
    initial_beliefs: dict[str, float]
    belief_provenance: str
    likelihood_provenance: str
    initial_entropy_bits: float | None
    final_beliefs: dict[str, float]
    final_entropy_bits: float | None
    entropy_reduction_bits: float | None
    selected_probes: list[str]
    probe_count: int
    estimated_cost_total: float
    measured_overhead: dict[str, Any]
    stopping_reason: str
    probe_steps: list[dict[str, Any]] = field(default_factory=list)
    excluded_probes: list[dict[str, Any]] = field(default_factory=list)
    total_registered_probes: int = 9
    latency_ms: float = 0.0
    evidence_refs: list[str] = field(default_factory=list)


def run_active_diagnostics(
    *,
    ranked_candidates: list[RankedCandidate],
    target_service: str,
    adapters: AdapterBundle,
    max_probes: int = 2,
    cost_budget: float = 5.0,
    available_sources: set[str] | None = None,
    strategy: str = "IG_OVER_COST",
    random_seed: int = 42,
) -> ActiveDiagnosisOutput:
    """Execute real Phase 7 + Phase 12C active diagnostics over all 9 registered probes.

    Strictly label-free! Excludes probes with LIKELIHOOD_UNAVAILABLE (behavioral probes)
    from IG selection while recording their exclusion honestly. Preserves EXPERT_PRIOR /
    HEURISTIC provenance and records negative entropy reductions if observed.
    """
    t0 = time.perf_counter()
    registry = ProbeRegistry.with_behavioral_probes()  # 9 probes: 6 operational + 3 behavioral
    lm = OutcomeLikelihoodModel()
    cost_est = DiagnosticCostEstimator()
    selector = ProbeSelector(registry=registry, likelihood_model=lm, cost_estimator=cost_est)
    executor = ReadOnlyProbeExecutor(
        prometheus=adapters.prometheus,
        loki=adapters.loki,
        tempo=adapters.tempo,
        cost_estimator=cost_est,
    )

    non_unknown = [c for c in ranked_candidates if c.cause_category != "UNKNOWN_CAUSE"]
    # Scope to target service & direct top candidates so entropy stays interpretable
    scored_map = {c.candidate_code: float(c.raw_score) for c in non_unknown[:8]}
    if not scored_map:
        return ActiveDiagnosisOutput(
            initial_beliefs={},
            belief_provenance="PRIOR_BASED",
            likelihood_provenance=lm.provenance,
            initial_entropy_bits=None,
            final_beliefs={},
            final_entropy_bits=None,
            entropy_reduction_bits=None,
            selected_probes=[],
            probe_count=0,
            estimated_cost_total=0.0,
            measured_overhead={"latency_ms": 0.0, "request_count": 0, "volume_bytes": 0, "measured_cost": 0.0},
            stopping_reason="NO_CANDIDATES",
            total_registered_probes=len(registry.list_all()),
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    prior_dist = estimate_beliefs_from_scores(scored_map, method="softmax", temperature=1.0)
    beliefs = dict(prior_dist.beliefs)
    h0 = shannon_entropy_bits(beliefs)
    stop_cfg = StoppingConfig(max_probes=max_probes, max_cost_budget=cost_budget)
    sources = available_sources if available_sources is not None else {"PROMETHEUS", "LOKI", "TEMPO", "HTTP_HEALTH", "BEHAVIORAL_API"}

    executed_codes: set[str] = set()
    selected_list: list[str] = []
    steps: list[dict[str, Any]] = []
    excluded_snapshot: list[dict[str, Any]] = []
    est_cost_total = 0.0
    tot_req = 0
    tot_bytes = 0
    tot_measured_cost = 0.0
    tot_probe_lat = 0.0
    evidence_refs: list[str] = []
    stop_reason = "MAX_PROBES_REACHED"

    for step_idx in range(1, max_probes + 1):
        norm_h = summarize_uncertainty(beliefs).normalized_entropy
        top_b = max(beliefs.values()) if beliefs else 0.0
        decision = selector.select_next(
            prior_beliefs=beliefs,
            target_service=target_service,
            strategy=strategy,
            random_seed=random_seed + step_idx,
            budget_remaining=max(0.0, cost_budget - est_cost_total),
            already_executed_codes=executed_codes,
            available_sources=sources,
        )
        if step_idx == 1:
            excluded_snapshot = [
                {"probe_code": c.probe_code, "exclusion_reason": c.exclusion_reason, "estimated_cost": c.estimated_cost}
                for c in decision.candidates
                if not c.eligible
            ]

        stop_dec = evaluate_stopping_policy(
            stop_cfg,
            normalized_entropy=norm_h,
            top_belief=top_b,
            probes_executed=len(selected_list),
            cost_spent=est_cost_total,
            elapsed_sec=time.perf_counter() - t0,
            candidate_count=len(beliefs),
            selection_status=decision.status,
        )
        if stop_dec.should_stop or decision.selected_probe_code is None:
            stop_reason = stop_dec.reason or decision.status
            break

        chosen_code = decision.selected_probe_code
        chosen_rec = next(c for c in decision.candidates if c.probe_code == chosen_code)
        probe_def = registry.get(chosen_code)
        assert probe_def is not None

        outcome = executor.execute(probe_def, target_service=target_service)
        executed_codes.add(chosen_code)
        selected_list.append(chosen_code)
        est_cost_total += float(chosen_rec.estimated_cost)
        tot_req += outcome.request_count
        tot_bytes += outcome.volume_bytes
        tot_measured_cost += outcome.measured_cost
        tot_probe_lat += outcome.latency_ms
        if outcome.external_ref:
            evidence_refs.append(outcome.external_ref)

        h_before = shannon_entropy_bits(beliefs)
        upd = bayesian_belief_update(beliefs, chosen_code, outcome.outcome_label.value, lm)
        beliefs = dict(upd.posterior_beliefs)

        steps.append(
            {
                "step": step_idx,
                "probe_code": chosen_code,
                "expected_information_gain_bits": chosen_rec.expected_information_gain,
                "estimated_cost": chosen_rec.estimated_cost,
                "utility": chosen_rec.utility,
                "exec_status": outcome.exec_status.value,
                "outcome_label": outcome.outcome_label.value,
                "summary_redacted": outcome.summary_redacted,
                "latency_ms": outcome.latency_ms,
                "request_count": outcome.request_count,
                "volume_bytes": outcome.volume_bytes,
                "measured_cost": outcome.measured_cost,
                "entropy_before_bits": round(h_before, 6),
                "entropy_after_bits": upd.entropy_after_bits,
                "entropy_delta_bits": upd.entropy_delta_bits,  # Negative if entropy increased!
            }
        )

    h_final = shannon_entropy_bits(beliefs)
    delta_h = round(h0 - h_final, 6)  # Positive = reduction; negative = uncertainty increased!
    return ActiveDiagnosisOutput(
        initial_beliefs=dict(prior_dist.beliefs),
        belief_provenance=prior_dist.provenance.value,
        likelihood_provenance=lm.provenance,
        initial_entropy_bits=round(h0, 6),
        final_beliefs=dict(beliefs),
        final_entropy_bits=round(h_final, 6),
        entropy_reduction_bits=delta_h,
        selected_probes=selected_list,
        probe_count=len(selected_list),
        estimated_cost_total=round(est_cost_total, 4),
        measured_overhead={
            "latency_ms": round(tot_probe_lat, 2),
            "request_count": tot_req,
            "volume_bytes": tot_bytes,
            "measured_cost": round(tot_measured_cost, 4),
        },
        stopping_reason=stop_reason,
        probe_steps=steps,
        excluded_probes=excluded_snapshot,
        total_registered_probes=len(registry.list_all()),
        latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        evidence_refs=sorted(set(evidence_refs)),
    )
