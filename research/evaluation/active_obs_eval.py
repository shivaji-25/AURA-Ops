from __future__ import annotations

import random
import time
from typing import Any

import numpy as np

from backend.app.diagnostics.belief_estimator import estimate_beliefs_from_scores
from backend.app.diagnostics.belief_updater import bayesian_belief_update
from backend.app.diagnostics.entropy import shannon_entropy_bits
from backend.app.diagnostics.information_gain import compute_expected_information_gain
from backend.app.diagnostics.outcome_model import OutcomeLikelihoodModel
from backend.app.diagnostics.probe_registry import ProbeRegistry
from research.datasets.non_circular_generator import (
    generate_split_trials,
    learn_empirical_likelihoods,
)
from research.evaluation.metrics import compute_brier_score, compute_rank_with_ties, compute_rca_summary
from research.statistics import (
    cohens_d_paired,
    describe,
    holm_bonferroni_adjust,
    mcnemar_exact_test,
    paired_bootstrap_ci,
    rank_biserial_effect_size,
    wilcoxon_paired_test,
)

STRATEGIES: tuple[str, ...] = (
    "NO_ADDITIONAL_PROBES",
    "RANDOM",
    "FIXED_ORDER",
    "COST_ONLY",
    "IG_ONLY",
    "IG_OVER_COST",
    "ALWAYS_ON",
)


def _eval_strategies_on_trials(
    trials,
    *,
    lm: OutcomeLikelihoodModel,
    budget_probes: int = 2,
    seed: int = 2027,
) -> dict[str, Any]:
    probes = ProbeRegistry().list_all()
    per_strat: dict[str, list[dict[str, Any]]] = {s: [] for s in STRATEGIES}
    progression_sum: dict[str, list[float]] = {s: [0.0, 0.0, 0.0] for s in STRATEGIES}

    for t_idx, tr in enumerate(trials):
        prior = estimate_beliefs_from_scores(tr.prior_scores, temperature=1.0).beliefs
        h0 = shannon_entropy_bits(prior)
        rank_init = compute_rank_with_ties(prior, tr.ground_truth_cause, mode="average")

        for strat in STRATEGIES:
            t0 = time.perf_counter()
            beliefs = dict(prior)
            used: set[str] = set()
            est_cost = 0.0
            meas_cost = 0.0
            max_k = len(probes) if strat == "ALWAYS_ON" else (0 if strat == "NO_ADDITIONAL_PROBES" else budget_probes)
            h_curve = [h0]
            expected_ig_sum = 0.0

            for step in range(max_k):
                rem = [p for p in probes if p.probe_code not in used]
                if not rem:
                    break
                if strat == "RANDOM":
                    chosen = random.Random(seed + t_idx * 31 + step).choice(rem)
                elif strat in ("FIXED_ORDER", "ALWAYS_ON"):
                    chosen = rem[0]
                elif strat == "COST_ONLY":
                    chosen = min(rem, key=lambda p: p.estimated_cost)
                elif strat == "IG_ONLY":
                    chosen = max(
                        rem,
                        key=lambda p: compute_expected_information_gain(beliefs, p.probe_code, lm).expected_information_gain_bits or 0.0,
                    )
                else:
                    chosen = max(
                        rem,
                        key=lambda p: (compute_expected_information_gain(beliefs, p.probe_code, lm).expected_information_gain_bits or 0.0) / p.estimated_cost,
                    )
                eig = compute_expected_information_gain(beliefs, chosen.probe_code, lm).expected_information_gain_bits or 0.0
                expected_ig_sum += eig
                used.add(chosen.probe_code)
                est_cost += chosen.estimated_cost
                meas_cost += tr.shifted_probe_costs[chosen.probe_code]
                upd = bayesian_belief_update(beliefs, chosen.probe_code, tr.outcomes_by_probe[chosen.probe_code], lm)
                beliefs = upd.posterior_beliefs
                h_curve.append(upd.entropy_after_bits)

            # Record H0, H1, H2 progression
            for k in range(3):
                progression_sum[strat][k] += h_curve[min(k, len(h_curve) - 1)]

            h_final = shannon_entropy_bits(beliefs)
            rank_final = compute_rank_with_ties(beliefs, tr.ground_truth_cause, mode="average")
            top_cand, top_p = max(beliefs.items(), key=lambda kv: kv[1])
            high_conf_wrong = bool(top_p >= 0.50 and top_cand != tr.ground_truth_cause)
            per_strat[strat].append(
                {
                    "trial_id": tr.trial_id,
                    "ground_truth": tr.ground_truth_cause,
                    "h_init": round(h0, 6),
                    "h_final": round(h_final, 6),
                    "delta_h": round(h0 - h_final, 6),
                    "rel_delta_h": round((h0 - h_final) / h0, 6) if h0 > 0 else 0.0,
                    "expected_ig_sum": round(expected_ig_sum, 6),
                    "rank_before": rank_init,
                    "rank_after": rank_final,
                    "rank_improved": bool(rank_init is not None and rank_final is not None and rank_final < rank_init),
                    "top1_bool": bool(rank_final is not None and rank_final <= 1.0),
                    "high_conf_wrong": high_conf_wrong,
                    "estimated_cost": round(est_cost, 4),
                    "shifted_actual_cost": round(meas_cost, 4),
                    "probes": len(used),
                    "brier": compute_brier_score(beliefs, tr.ground_truth_cause),
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3),
                }
            )

    n_t = max(len(trials), 1)
    summary: list[dict[str, Any]] = []
    for strat in STRATEGIES:
        rows = per_strat[strat]
        rca_before = compute_rca_summary([r["rank_before"] for r in rows])
        rca_after = compute_rca_summary([r["rank_after"] for r in rows])
        summary.append(
            {
                "strategy": strat,
                "likelihood_model": lm.version,
                "n": len(rows),
                "top1_before": rca_before["top1"],
                "top1_after": rca_after["top1"],
                "top3_after": rca_after["top3"],
                "mrr_before": rca_before["mrr"],
                "mrr_after": rca_after["mrr"],
                "mean_h_init": describe([r["h_init"] for r in rows]).mean,
                "mean_h_final": describe([r["h_final"] for r in rows]).mean,
                "mean_delta_h": describe([r["delta_h"] for r in rows]).mean,
                "mean_rel_delta_h": describe([r["rel_delta_h"] for r in rows]).mean,
                "mean_expected_ig": describe([r["expected_ig_sum"] for r in rows]).mean,
                "mean_est_cost": describe([r["estimated_cost"] for r in rows]).mean,
                "mean_shifted_cost": describe([r["shifted_actual_cost"] for r in rows]).mean,
                "mean_probes": round(float(np.mean([r["probes"] for r in rows])), 2),
                "mean_brier": describe([r["brier"] for r in rows if r["brier"] is not None]).mean,
                "mean_latency_ms": describe([r["latency_ms"] for r in rows]).mean,
                "entropy_increased_count": sum(1 for r in rows if r["delta_h"] < 0),
                "high_conf_wrong_count": sum(1 for r in rows if r["high_conf_wrong"]),
            }
        )

    # Paired statistical tests + Holm-Bonferroni correction (m=6)
    igc_mrr = [1.0 / r["rank_after"] for r in per_strat["IG_OVER_COST"] if r["rank_after"] is not None]
    igc_top1 = [r["top1_bool"] for r in per_strat["IG_OVER_COST"]]
    igc_cost = [r["shifted_actual_cost"] for r in per_strat["IG_OVER_COST"]]
    raw_ps: dict[str, float | None] = {}
    paired: dict[str, Any] = {}
    for cmp in ("NO_ADDITIONAL_PROBES", "RANDOM", "FIXED_ORDER", "COST_ONLY", "IG_ONLY", "ALWAYS_ON"):
        cmp_mrr = [1.0 / r["rank_after"] for r in per_strat[cmp] if r["rank_after"] is not None]
        cmp_top1 = [r["top1_bool"] for r in per_strat[cmp]]
        cmp_cost = [r["shifted_actual_cost"] for r in per_strat[cmp]]
        w = wilcoxon_paired_test(igc_mrr, cmp_mrr)
        raw_ps[cmp] = w["p_value"] if isinstance(w["p_value"], float) else None
        paired[f"IG_OVER_COST_vs_{cmp}"] = {
            "mrr_bootstrap_95ci": paired_bootstrap_ci(igc_mrr, cmp_mrr, seed=seed),
            "mrr_wilcoxon": w,
            "cohens_d": cohens_d_paired(igc_mrr, cmp_mrr),
            "rank_biserial_r": rank_biserial_effect_size(igc_mrr, cmp_mrr),
            "mcnemar_top1": mcnemar_exact_test(igc_top1, cmp_top1),
            "shifted_cost_bootstrap_95ci": paired_bootstrap_ci(igc_cost, cmp_cost, seed=seed),
        }
    holm = holm_bonferroni_adjust(raw_ps, alpha=0.05)
    for cmp, adj in holm.items():
        paired[f"IG_OVER_COST_vs_{cmp}"]["holm_bonferroni"] = adj

    curves = {s: [round(v / n_t, 4) for v in vals] for s, vals in progression_sum.items()}
    return {"summary": summary, "paired_stats": paired, "entropy_curves": curves}


def run_non_circular_active_obs_evaluation(
    *,
    n_calib: int = 60,
    n_test: int = 40,
    budget_probes: int = 2,
    seed: int = 2027,
) -> dict[str, Any]:
    """Compare EXPERT_PRIOR vs EMPIRICAL (learned on independent calib split) on held-out test split."""
    calib_trials = generate_split_trials(split="calib", n_trials=n_calib, seed=seed)
    test_trials = generate_split_trials(split="test", n_trials=n_test, seed=seed + 10_000)

    expert_lm = OutcomeLikelihoodModel()
    emp_lm = learn_empirical_likelihoods(calib_trials, laplace_alpha=1.0)

    res_expert = _eval_strategies_on_trials(test_trials, lm=expert_lm, budget_probes=budget_probes, seed=seed)
    res_emp = _eval_strategies_on_trials(test_trials, lm=emp_lm, budget_probes=budget_probes, seed=seed)

    return {
        "provenance": "NON_CIRCULAR_SYNTHETIC_MISMATCHED_WORLD_HELD_OUT_TEST",
        "n_calib": n_calib,
        "n_test": n_test,
        "budget_probes": budget_probes,
        "seed": seed,
        "expert_prior": res_expert,
        "empirical_calib": res_emp,
    }
