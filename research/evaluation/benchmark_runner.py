from __future__ import annotations

import csv
import hashlib
import json
import platform
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.diagnostics.belief_estimator import estimate_beliefs_from_scores
from backend.app.diagnostics.belief_updater import bayesian_belief_update
from backend.app.diagnostics.entropy import shannon_entropy_bits
from backend.app.diagnostics.information_gain import compute_expected_information_gain
from backend.app.diagnostics.outcome_model import OutcomeLikelihoodModel
from backend.app.diagnostics.probe_registry import ProbeRegistry
from research.evaluation.metrics import compute_brier_score, compute_rank_with_ties, compute_rca_summary
from research.evaluation.statistical_analysis import describe, paired_bootstrap_ci, wilcoxon_paired_test

RESULTS_DIR = REPO_ROOT / "research" / "results"
TABLES_DIR = REPO_ROOT / "research" / "tables"
FIGURES_DIR = REPO_ROOT / "research" / "figures"

CANDIDATES = [
    "SERVICE_UNAVAILABLE:booking-service",
    "DOWNSTREAM_LATENCY:booking-service",
    "NETWORK_DELAY:booking-service",
    "APP_EXCEPTION:booking-service",
    "DB_POOL_EXHAUSTION:booking-service",
    "CPU_SATURATION:booking-service",
    "MEMORY_PRESSURE:booking-service",
]

STRATEGIES = (
    "NO_ADDITIONAL_PROBES",
    "RANDOM",
    "FIXED_ORDER",
    "COST_ONLY",
    "IG_ONLY",
    "IG_OVER_COST",
    "ALWAYS_ON",
)


def _sample_outcome(rng: random.Random, lm: OutcomeLikelihoodModel, probe_code: str, gt_cause: str, noise_flip: float = 0.10) -> str:
    """Sample realistic noisy probe outcome from true cause (NOT noiseless self-fulfilling oracle!)."""
    dist = lm.get_likelihoods(probe_code, gt_cause) or {"NORMAL": 0.7, "ELEVATED": 0.2, "CRITICAL": 0.05, "INCONCLUSIVE": 0.05}
    if rng.random() < noise_flip:
        return rng.choice(list(dist.keys()))
    r = rng.random()
    acc = 0.0
    for k, v in dist.items():
        acc += v
        if r <= acc:
            return k
    return list(dist.keys())[-1]


def _run_active_obs_benchmark(*, n_trials: int = 30, budget_probes: int = 2, seed: int = 2026) -> dict[str, Any]:
    rng = random.Random(seed)
    lm = OutcomeLikelihoodModel()
    preg = ProbeRegistry()
    probes = preg.list_all()

    per_strategy: dict[str, list[dict[str, Any]]] = {s: [] for s in STRATEGIES}

    for trial in range(n_trials):
        gt = rng.choice(CANDIDATES)
        # Ambiguous near-uniform initial heuristic scores (realistic hard incidents)
        base_scores = {c: 0.5 + rng.uniform(-0.08, 0.08) for c in CANDIDATES}
        prior = estimate_beliefs_from_scores(base_scores, temperature=1.0).beliefs
        h_init = shannon_entropy_bits(prior)
        # Pre-sample outcomes per (trial, probe) so ALL strategies see IDENTICAL ground-truth outcomes!
        outcomes = {p.probe_code: _sample_outcome(rng, lm, p.probe_code, gt, noise_flip=0.12) for p in probes}

        for strat in STRATEGIES:
            beliefs = dict(prior)
            used: set[str] = set()
            cost_spent = 0.0
            max_k = len(probes) if strat == "ALWAYS_ON" else (0 if strat == "NO_ADDITIONAL_PROBES" else budget_probes)

            for _ in range(max_k):
                rem = [p for p in probes if p.probe_code not in used]
                if not rem:
                    break
                if strat == "RANDOM":
                    chosen = random.Random(seed + trial * 17 + len(used)).choice(rem)
                elif strat in ("FIXED_ORDER", "ALWAYS_ON"):
                    chosen = rem[0]
                elif strat == "COST_ONLY":
                    chosen = min(rem, key=lambda p: p.estimated_cost)
                elif strat == "IG_ONLY":
                    chosen = max(rem, key=lambda p: compute_expected_information_gain(beliefs, p.probe_code, lm).expected_information_gain_bits or 0.0)
                else:  # IG_OVER_COST
                    chosen = max(rem, key=lambda p: (compute_expected_information_gain(beliefs, p.probe_code, lm).expected_information_gain_bits or 0.0) / p.estimated_cost)

                used.add(chosen.probe_code)
                cost_spent += chosen.estimated_cost
                upd = bayesian_belief_update(beliefs, chosen.probe_code, outcomes[chosen.probe_code], lm)
                beliefs = upd.posterior_beliefs

            h_final = shannon_entropy_bits(beliefs)
            rank = compute_rank_with_ties(beliefs, gt, mode="average")
            brier = compute_brier_score(beliefs, gt)
            per_strategy[strat].append({
                "trial": trial,
                "ground_truth": gt,
                "h_init": round(h_init, 6),
                "h_final": round(h_final, 6),
                "delta_h": round(h_init - h_final, 6),
                "rank": rank,
                "top1": 1.0 if (rank is not None and rank <= 1.0) else 0.0,
                "cost": round(cost_spent, 4),
                "probes": len(used),
                "brier": brier,
            })

    summary: list[dict[str, Any]] = []
    for strat in STRATEGIES:
        rows = per_strategy[strat]
        rca_s = compute_rca_summary([r["rank"] for r in rows])
        dh_s = describe([r["delta_h"] for r in rows])
        cost_s = describe([r["cost"] for r in rows])
        brier_s = describe([r["brier"] for r in rows if r["brier"] is not None])
        summary.append({
            "strategy": strat,
            "n": rca_s["n"],
            "top1": rca_s["top1"],
            "top3": rca_s["top3"],
            "mrr": rca_s["mrr"],
            "mean_delta_h": dh_s.mean,
            "mean_cost": cost_s.mean,
            "mean_probes": round(float(np.mean([r["probes"] for r in rows])), 2),
            "mean_brier": brier_s.mean,
            "entropy_increased_count": sum(1 for r in rows if r["delta_h"] < 0),
        })

    # Paired stats: IG_OVER_COST vs RANDOM and vs FIXED_ORDER and vs IG_ONLY
    stats_out = {}
    igc_mrr = [1.0 / r["rank"] for r in per_strategy["IG_OVER_COST"]]
    igc_cost = [r["cost"] for r in per_strategy["IG_OVER_COST"]]
    for cmp in ("NO_ADDITIONAL_PROBES", "RANDOM", "FIXED_ORDER", "COST_ONLY", "IG_ONLY", "ALWAYS_ON"):
        cmp_mrr = [1.0 / r["rank"] for r in per_strategy[cmp]]
        cmp_cost = [r["cost"] for r in per_strategy[cmp]]
        stats_out[f"IG_OVER_COST_vs_{cmp}"] = {
            "mrr_bootstrap_95ci": paired_bootstrap_ci(igc_mrr, cmp_mrr, seed=seed),
            "mrr_wilcoxon": wilcoxon_paired_test(igc_mrr, cmp_mrr),
            "cost_bootstrap_95ci": paired_bootstrap_ci(igc_cost, cmp_cost, seed=seed),
        }

    return {"summary": summary, "paired_stats": stats_out, "raw_per_strategy": per_strategy}


def _write_svg_bar_chart(path: Path, title: str, subtitle: str, labels: list[str], values: list[float], color: str = "#38bdf8", max_val: float | None = None) -> None:
    w, h = 760, 380
    pad_l, pad_r, pad_t, pad_b = 64, 30, 68, 92
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    vmax = max_val if max_val is not None else max(values + [0.001]) * 1.15
    bar_w = max(18, int(cw / max(len(labels), 1) * 0.62))
    step = cw / max(len(labels), 1)

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="background:#0b1220;font-family:Inter,Segoe UI,sans-serif">',
        f'<text x="{pad_l}" y="30" fill="#e2e8f0" font-size="16" font-weight="700">{title}</text>',
        f'<text x="{pad_l}" y="49" fill="#94a3b8" font-size="11">{subtitle}</text>',
        f'<line x1="{pad_l}" y1="{pad_t+ch}" x2="{pad_l+cw}" y2="{pad_t+ch}" stroke="#334155" stroke-width="1"/>',
    ]
    for i in range(5):
        y = pad_t + ch - (ch * i / 4)
        v = vmax * i / 4
        lines.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l+cw}" y2="{y:.1f}" stroke="#1e293b" stroke-dasharray="3,3"/>')
        lines.append(f'<text x="{pad_l-8}" y="{y+4:.1f}" fill="#64748b" font-size="10" text-anchor="end">{v:.2f}</text>')

    for idx, (lbl, val) in enumerate(zip(labels, values)):
        cx = pad_l + step * idx + step / 2
        bh = (val / vmax) * ch if vmax > 0 else 0
        x = cx - bar_w / 2
        y = pad_t + ch - bh
        lines.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{bh:.1f}" rx="4" fill="{color}"/>')
        lines.append(f'<text x="{cx:.1f}" y="{y-6:.1f}" fill="#e2e8f0" font-size="10" font-weight="600" text-anchor="middle">{val:.3f}</text>')
        short = lbl.replace("NO_ADDITIONAL_PROBES", "NONE").replace("IG_OVER_COST", "IG/COST").replace("FIXED_ORDER", "FIXED")
        lines.append(f'<text x="{cx:.1f}" y="{pad_t+ch+18}" fill="#cbd5e1" font-size="10" text-anchor="middle">{short}</text>')

    lines.append('</svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def run_phase12_evaluation() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    ao = _run_active_obs_benchmark(n_trials=30, budget_probes=2, seed=2026)

    # Save active observability comparison CSV table
    csv_path = TABLES_DIR / "active_observability_comparison.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ao["summary"][0].keys()))
        w.writeheader()
        w.writerows(ao["summary"])

    # Save vector SVG figures (clearly marked SYNTHETIC_BENCHMARK!)
    labels = [r["strategy"] for r in ao["summary"]]
    _write_svg_bar_chart(
        FIGURES_DIR / "active_obs_mrr.svg",
        "Active Observability: Mean Reciprocal Rank (MRR)",
        "SYNTHETIC_BENCHMARK | N=30 paired trials | budget=2 probes | 12% outcome noise | EXPERT_PRIOR",
        labels, [r["mrr"] or 0.0 for r in ao["summary"]], color="#38bdf8", max_val=1.0,
    )
    _write_svg_bar_chart(
        FIGURES_DIR / "active_obs_entropy_reduction.svg",
        "Active Observability: Mean Entropy Reduction (bits)",
        "SYNTHETIC_BENCHMARK | N=30 paired trials | budget=2 probes | H(C|E) - H(C|E,q,o)",
        labels, [max(0.0, r["mean_delta_h"] or 0.0) for r in ao["summary"]], color="#22c55e",
    )
    _write_svg_bar_chart(
        FIGURES_DIR / "active_obs_cost.svg",
        "Active Observability: Mean Estimated Diagnostic Cost",
        "SYNTHETIC_BENCHMARK | N=30 paired trials | cost-v1.0 ordinal prior units",
        labels, [r["mean_cost"] or 0.0 for r in ao["summary"]], color="#f59e0b",
    )

    p11_bytes = (REPO_ROOT / "experiments" / "results" / "RUN-A6592069.json").read_bytes()
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "phase11_dataset_sha256": hashlib.sha256(p11_bytes).hexdigest(),
        "provenance": "SYNTHETIC_BENCHMARK_EXPERT_PRIOR_NOT_REAL_CALIBRATION",
        "n_paired_trials": 30,
        "noise_flip_rate": 0.12,
        "budget_probes": 2,
        "random_seed": 2026,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
        "active_observability_summary": ao["summary"],
        "paired_statistics": ao["paired_stats"],
    }
    (RESULTS_DIR / "phase12_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_phase12_evaluation()
    print(f"Phase 12 evaluation complete in {rep['elapsed_ms']} ms (N={rep['n_paired_trials']} paired synthetic trials)")
    print(f"{'STRATEGY':22s} {'TOP1':>6s} {'TOP3':>6s} {'MRR':>6s} {'dH':>8s} {'COST':>6s} {'BRIER':>7s} {'H_UP':>5s}")
    for r in rep["active_observability_summary"]:
        print(f"{r['strategy']:22s} {r['top1']:6.3f} {r['top3']:6.3f} {r['mrr']:6.3f} {r['mean_delta_h']:8.4f} {r['mean_cost']:6.2f} {r['mean_brier']:7.4f} {r['entropy_increased_count']:5d}")
    print("\nPaired Stats (IG_OVER_COST vs baselines):")
    for k, v in rep["paired_statistics"].items():
        print(f"  {k}: MRR diff={v['mrr_bootstrap_95ci']['mean_diff']} CI={v['mrr_bootstrap_95ci']['ci_low']}..{v['mrr_bootstrap_95ci']['ci_high']} p={v['mrr_wilcoxon']['p_value']}")
