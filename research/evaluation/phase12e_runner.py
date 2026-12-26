from __future__ import annotations

import csv
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research.ablations import run_ablation_study
from research.baselines import run_rca_baselines
from research.datasets import validate_experiment_json_file
from research.evaluation.active_obs_eval import run_non_circular_active_obs_evaluation
from research.evaluation.behavioral_eval import run_behavioral_invariant_evaluation
from research.evaluation.detection_eval import run_detection_ml_evaluation
from research.evaluation.remediation_eval import run_remediation_simulation_evaluation
from research.statistics.tests import holm_bonferroni_adjust
from research.visualization import (
    write_bar_chart_svg,
    write_confusion_matrix_svg,
    write_grouped_bar_svg,
    write_line_chart_svg,
    write_scatter_svg,
)

RESULTS_DIR = REPO_ROOT / "research" / "results"
TABLES_DIR = REPO_ROOT / "research" / "tables"
FIGURES_DIR = REPO_ROOT / "research" / "figures"
EXP_RESULTS_DIR = REPO_ROOT / "experiments" / "results"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            flat = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()}
            w.writerow(flat)


def _measure_docker_memory_mib() -> list[tuple[str, float]]:
    """Read live container RSS from Docker Desktop (returns empty list if Docker unreachable)."""
    try:
        proc = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.MemUsage}}"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        out: list[tuple[str, float]] = []
        for line in proc.stdout.splitlines():
            if "|" not in line:
                continue
            name, mem_part = line.split("|", 1)
            tok = mem_part.split("/", 1)[0].strip()
            if tok.endswith("GiB"):
                val = float(tok[:-3]) * 1024.0
            elif tok.endswith("MiB"):
                val = float(tok[:-3])
            elif tok.endswith("KiB"):
                val = float(tok[:-3]) / 1024.0
            else:
                continue
            out.append((name.replace("cinebook-", "").replace("aura-", ""), round(val, 1)))
        out.sort(key=lambda x: -x[1])
        return out
    except Exception:
        return []


def run_phase12e_evaluation(*, seed: int = 2027) -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    # 1. Dataset quality audit (immutable originals preserved!)
    audits = []
    p11_path = EXP_RESULTS_DIR / "RUN-A6592069.json"
    p11_notice = EXP_RESULTS_DIR / "RUN-A6592069_VALIDITY_NOTICE.json"
    if p11_path.exists():
        audits.append(validate_experiment_json_file(p11_path, validity_notice_path=p11_notice).__dict__)
    for fn in sorted(EXP_RESULTS_DIR.glob("P12D-*_*.json")):
        audits.append(validate_experiment_json_file(fn).__dict__)

    # 2. Re-verify historical Phase 12 Holm-Bonferroni correction (preserved file, read-only!)
    hist_path = RESULTS_DIR / "phase12_evaluation.json"
    hist_holm: dict[str, Any] = {}
    if hist_path.exists():
        hist = json.loads(hist_path.read_text(encoding="utf-8"))
        raw_p = {
            k.replace("IG_OVER_COST_vs_", ""): v["mrr_wilcoxon"]["p_value"]
            for k, v in hist.get("paired_statistics", {}).items()
        }
        hist_holm = holm_bonferroni_adjust(raw_p, alpha=0.05)

    # 3. Core Phase 12E evaluations
    det_res = run_detection_ml_evaluation(seed=seed)
    bsl_res = run_rca_baselines(random_seed=42)
    abl_res = run_ablation_study(random_seed=42)
    ao_res = run_non_circular_active_obs_evaluation(n_calib=60, n_test=40, budget_probes=2, seed=seed)
    beh_res = run_behavioral_invariant_evaluation()
    rem_res = run_remediation_simulation_evaluation()
    docker_mem = _measure_docker_memory_mib()

    # 4. Export CSV source tables
    _write_csv(TABLES_DIR / "p12e_detection_comparison.csv", det_res["summary"])
    _write_csv(TABLES_DIR / "p12e_rca_baselines_b1_to_b5.csv", bsl_res["summary"])
    _write_csv(TABLES_DIR / "p12e_ablation_a1_to_a7.csv", abl_res["summary"])
    _write_csv(TABLES_DIR / "p12e_active_obs_non_circular_expert.csv", ao_res["expert_prior"]["summary"])
    _write_csv(TABLES_DIR / "p12e_active_obs_non_circular_empirical.csv", ao_res["empirical_calib"]["summary"])
    _write_csv(TABLES_DIR / "p12e_behavioral_comparison.csv", beh_res["http200_silent_failure_comparison"])
    _write_csv(TABLES_DIR / "p12e_remediation_simulation.csv", rem_res["per_scenario"])
    if docker_mem:
        _write_csv(TABLES_DIR / "p12e_docker_memory_mib.csv", [{"container": n, "mem_mib": m} for n, m in docker_mem])

    # 5. Generate 15 academic vector SVG figures (zero fabricated values!)
    figs_generated: list[str] = []
    det_short = [r["detector"].replace("_", " ").replace("STABILIZED ", "STAB ").replace("ORIGINAL ", "ORIG ").replace("ROLLING BASELINE 2SIGMA", "ROLL 2s") for r in det_res["summary"]]
    # Fig 01 — Detection algorithm accuracy & FPR
    write_grouped_bar_svg(
        FIGURES_DIR / "fig01_detection_comparison.svg",
        title="Figure 01: Anomaly Detection Algorithm Comparison",
        subtitle="SYNTHETIC HELD-OUT (N=60: 20 normal, 10 idle-to-active, 30 faults) | IF train=120 normal",
        y_label="Score (0-1)",
        categories=det_short,
        series={
            "Accuracy": [r["accuracy"] or 0.0 for r in det_res["summary"]],
            "FPR": [r["fpr"] or 0.0 for r in det_res["summary"]],
        },
        max_val=1.05,
    )
    figs_generated.append("fig01_detection_comparison.svg")

    # Fig 02 — Precision, Recall, F1
    write_grouped_bar_svg(
        FIGURES_DIR / "fig02_precision_recall_f1.svg",
        title="Figure 02: Precision, Recall and F1-Score by Detector",
        subtitle="SYNTHETIC HELD-OUT (N=60) | Shows naive Z-score FP collapse vs stabilized Z-score v1.1",
        y_label="Metric Value",
        categories=det_short,
        series={
            "Precision": [r["precision"] or 0.0 for r in det_res["summary"]],
            "Recall": [r["recall"] or 0.0 for r in det_res["summary"]],
            "F1": [r["f1"] or 0.0 for r in det_res["summary"]],
        },
        max_val=1.05,
    )
    figs_generated.append("fig02_precision_recall_f1.svg")

    # Fig 03 — Confusion matrices
    write_confusion_matrix_svg(
        FIGURES_DIR / "fig03_confusion_matrices.svg",
        title="Figure 03: Detector Confusion Matrices (Held-Out Test Set)",
        subtitle="SYNTHETIC HELD-OUT (N=60: 30 positive faults, 30 negative incl. 10 idle-to-active)",
        matrices=[(det_short[i], r["tp"], r["fp"], r["fn"], r["tn"]) for i, r in enumerate(det_res["summary"])],
    )
    figs_generated.append("fig03_confusion_matrices.svg")

    # Fig 04 — Top-1 and Top-3 RCA accuracy (B1-B5 vs AURA-Ops)
    bsl_lbl = [r["baseline"].replace("AURA_OPS_FULL", "AURA-Ops") for r in bsl_res["summary"]]
    write_grouped_bar_svg(
        FIGURES_DIR / "fig04_rca_top1_top3.svg",
        title="Figure 04: Top-1 and Top-3 RCA Accuracy (B1-B5 vs AURA-Ops)",
        subtitle="TELEMETRY_REPLAY / FIXTURE / SIMULATED (F02-F12, N=11) | Zero label leakage",
        y_label="Accuracy (0-1)",
        categories=bsl_lbl,
        series={
            "Top-1": [r["final_top1"] or 0.0 for r in bsl_res["summary"]],
            "Top-3": [r["final_top3"] or 0.0 for r in bsl_res["summary"]],
        },
        max_val=1.05,
    )
    figs_generated.append("fig04_rca_top1_top3.svg")

    # Fig 05 — MRR comparison (non-circular held-out test N=40: Expert vs Empirical)
    exp_sum = ao_res["expert_prior"]["summary"]
    emp_sum = ao_res["empirical_calib"]["summary"]
    ao_short = [r["strategy"].replace("NO_ADDITIONAL_PROBES", "NONE").replace("IG_OVER_COST", "IG/COST").replace("FIXED_ORDER", "FIXED") for r in exp_sum]
    write_grouped_bar_svg(
        FIGURES_DIR / "fig05_mrr_comparison.svg",
        title="Figure 05: Non-Circular MRR Comparison (Expert vs Empirical Likelihoods)",
        subtitle="NON-CIRCULAR MISMATCHED WORLD | calib=60, held-out test=40 | budget=2 probes",
        y_label="Mean Reciprocal Rank (MRR)",
        categories=ao_short,
        series={
            "EXPERT_PRIOR": [r["mrr_after"] or 0.0 for r in exp_sum],
            "EMPIRICAL_CALIB": [r["mrr_after"] or 0.0 for r in emp_sum],
        },
        max_val=1.0,
    )
    figs_generated.append("fig05_mrr_comparison.svg")

    # Fig 06 — Entropy before and after diagnosis
    write_grouped_bar_svg(
        FIGURES_DIR / "fig06_entropy_before_after.svg",
        title="Figure 06: Mean Shannon Entropy Before vs After Diagnosis",
        subtitle="NON-CIRCULAR TEST (N=40) | EMPIRICAL_CALIB likelihoods | bits",
        y_label="Shannon Entropy (bits)",
        categories=ao_short,
        series={
            "H_init": [r["mean_h_init"] or 0.0 for r in emp_sum],
            "H_final": [r["mean_h_final"] or 0.0 for r in emp_sum],
        },
    )
    figs_generated.append("fig06_entropy_before_after.svg")

    # Fig 07 — Entropy progression across probes
    curves = ao_res["empirical_calib"]["entropy_curves"]
    write_line_chart_svg(
        FIGURES_DIR / "fig07_entropy_progression.svg",
        title="Figure 07: Mean Entropy Progression Across Diagnostic Probes",
        subtitle="NON-CIRCULAR TEST (N=40) | EMPIRICAL_CALIB | Steps 0 -> 1 -> 2",
        x_label="Diagnostic Step (Probes Executed)",
        y_label="Mean Entropy H(C|E) [bits]",
        x_labels=["Step 0", "Step 1", "Step 2"],
        series={k.replace("NO_ADDITIONAL_PROBES", "NONE").replace("IG_OVER_COST", "IG/COST").replace("FIXED_ORDER", "FIXED"): v for k, v in curves.items()},
    )
    figs_generated.append("fig07_entropy_progression.svg")

    # Fig 08 — Information gain vs shifted cost
    write_scatter_svg(
        FIGURES_DIR / "fig08_ig_vs_cost.svg",
        title="Figure 08: Expected Information Gain vs Shifted Collection Cost",
        subtitle="NON-CIRCULAR TEST (N=40) | EMPIRICAL_CALIB | Shifted actual cost units",
        x_label="Mean Shifted Diagnostic Cost",
        y_label="Mean Expected IG Sum (bits)",
        points=[(ao_short[i], r["mean_shifted_cost"] or 0.0, r["mean_expected_ig"] or 0.0) for i, r in enumerate(emp_sum)],
    )
    figs_generated.append("fig08_ig_vs_cost.svg")

    # Fig 09 — Probes vs MRR accuracy
    write_scatter_svg(
        FIGURES_DIR / "fig09_probes_vs_accuracy.svg",
        title="Figure 09: Mean Probes Executed vs Post-Diagnosis MRR",
        subtitle="NON-CIRCULAR TEST (N=40) | EMPIRICAL_CALIB | 6 total operational probes",
        x_label="Mean Probes Executed",
        y_label="Post-Diagnosis MRR",
        points=[(ao_short[i], r["mean_probes"] or 0.0, r["mrr_after"] or 0.0) for i, r in enumerate(emp_sum)],
    )
    figs_generated.append("fig09_probes_vs_accuracy.svg")

    # Fig 10 — Diagnostic latency comparison
    write_bar_chart_svg(
        FIGURES_DIR / "fig10_diagnostic_latency.svg",
        title="Figure 10: Mean Diagnostic Decision Latency by Strategy (ms)",
        subtitle="NON-CIRCULAR TEST (N=40) | In-memory Bayesian update + selection overhead",
        y_label="Mean Latency (ms)",
        labels=ao_short,
        values=[r["mean_latency_ms"] or 0.0 for r in emp_sum],
        color="#0072B2",
    )
    figs_generated.append("fig10_diagnostic_latency.svg")

    # Fig 11 — Telemetry collection overhead (shifted cost by strategy)
    write_bar_chart_svg(
        FIGURES_DIR / "fig11_telemetry_overhead.svg",
        title="Figure 11: Mean Shifted Telemetry Collection Cost by Strategy",
        subtitle="NON-CIRCULAR TEST (N=40) | Compare IG/COST vs ALWAYS_ON overhead",
        y_label="Shifted Cost Units",
        labels=ao_short,
        values=[r["mean_shifted_cost"] or 0.0 for r in emp_sum],
        color="#E69F00",
        value_fmt="{:.2f}",
    )
    figs_generated.append("fig11_telemetry_overhead.svg")

    # Fig 12 — Behavioral detection coverage (live coverage vs HTTP-200 fixture recall)
    beh_cmp = beh_res["http200_silent_failure_comparison"]
    write_bar_chart_svg(
        FIGURES_DIR / "fig12_behavioral_coverage.svg",
        title="Figure 12: Silent HTTP-200 Business Failure Recall",
        subtitle="FIXTURE BENCHMARK (n=10: 4 HTTP-200 violations, 6 valid) | Live DB coverage: 1/11 (9.09%)",
        y_label="Recall (0-1)",
        labels=[r["approach"].replace("INFRA_PLUS_ANOMALY_DET", "INFRA+AD").replace("INFRA_PLUS_BEHAVIORAL", "INFRA+BEH").replace("AURA_OPS_FULL", "AURA-Ops") for r in beh_cmp],
        values=[r["recall"] or 0.0 for r in beh_cmp],
        color="#009E73",
        max_val=1.05,
    )
    figs_generated.append("fig12_behavioral_coverage.svg")

    # Fig 13 — Simulated remediation false-closure rate
    rs = rem_res["summary"]
    write_bar_chart_svg(
        FIGURES_DIR / "fig13_simulated_remediation.svg",
        title="Figure 13: Simulated False-Closure Rate (SIMULATION_ONLY)",
        subtitle="All 6 SimulationScenario states | ZERO real recovery or real MTTR claimed",
        y_label="False-Closure Rate (0-1)",
        labels=["Without Verify (A4)", "With Progressive Verify (A1)"],
        values=[rs["false_closure_rate_without_verify"], rs["false_closure_rate_with_verify"]],
        color="#D55E00",
        max_val=1.0,
    )
    figs_generated.append("fig13_simulated_remediation.svg")

    # Fig 14 — Ablation study comparison (MRR)
    abl_lbl = [r["ablation"].replace("A1_COMPLETE", "A1 Full").replace("A2_NO_INVARIANTS", "A2 -Inv").replace("A3_NO_ACTIVE_OBS", "A3 -Act").replace("A4_NO_PROGRESSIVE_VERIFY", "A4 -Ver").replace("A5_NO_DEP_GRAPH", "A5 -Dep").replace("A6_NO_TEMPORAL_CORR", "A6 -Tmp").replace("A7_NO_DIAG_COST", "A7 -Cost") for r in abl_res["summary"]]
    write_bar_chart_svg(
        FIGURES_DIR / "fig14_ablation_comparison.svg",
        title="Figure 14: Single-Component Ablation Study (MRR)",
        subtitle="TELEMETRY_REPLAY / FIXTURE / SIMULATED (F02-F12, N=11) | A4 impacts false-closure rate",
        y_label="Mean Reciprocal Rank (MRR)",
        labels=abl_lbl,
        values=[r["mrr"] or 0.0 for r in abl_res["summary"]],
        color="#CC79A7",
        max_val=1.0,
    )
    figs_generated.append("fig14_ablation_comparison.svg")

    # Fig 15 — Real measured Docker container memory RSS (MiB)
    if docker_mem:
        write_bar_chart_svg(
            FIGURES_DIR / "fig15_cpu_memory_overhead.svg",
            title="Figure 15: Live Docker Container Memory Footprint (MiB)",
            subtitle="LIVE MEASUREMENT | 15 running containers on 15.69 GB RAM Windows 11 host (7.602 GiB cap)",
            y_label="Memory RSS (MiB)",
            labels=[n for n, _ in docker_mem],
            values=[m for _, m in docker_mem],
            color="#56B4E9",
            value_fmt="{:.0f}",
        )
        figs_generated.append("fig15_cpu_memory_overhead.svg")

    full_report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "random_seed": seed,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "dataset_quality_audits": audits,
        "historical_phase12_holm_bonferroni": hist_holm,
        "detection_ml_evaluation": det_res,
        "rca_baselines_b1_to_b5": bsl_res,
        "ablation_study_a1_to_a7": abl_res,
        "non_circular_active_observability": ao_res,
        "behavioral_invariant_evaluation": beh_res,
        "remediation_simulation_evaluation": rem_res,
        "docker_memory_mib": [{"container": n, "mem_mib": m} for n, m in docker_mem],
        "figures_generated": figs_generated,
        "png_pdf_export_note": "matplotlib/Pillow not installed in backend/.venv; exported crisp academic vector SVGs + CSV source data without adding bulky packages.",
    }
    (RESULTS_DIR / "phase12e_full_evaluation.json").write_text(json.dumps(full_report, indent=2), encoding="utf-8")
    return full_report


if __name__ == "__main__":
    rep = run_phase12e_evaluation()
    print(f"Phase 12E evaluation complete in {rep['elapsed_ms']} ms | figures={len(rep['figures_generated'])}")
    print("\n--- Detection ML (Held-out N=60) ---")
    for r in rep["detection_ml_evaluation"]["summary"]:
        print(f"  {r['detector']:26s} acc={r['accuracy']} prec={r['precision']} rec={r['recall']} f1={r['f1']} fpr={r['fpr']} fa/hr={r['false_alerts_per_hr_proj']}")
    print("\n--- RCA Baselines (F02-F12, N=11) ---")
    for r in rep["rca_baselines_b1_to_b5"]["summary"]:
        print(f"  {r['baseline']:14s} init_mrr={r['rca_initial_mrr']} fin_top1={r['final_top1']} fin_top3={r['final_top3']} fin_mrr={r['final_mrr']} cost={r['mean_cost']} dH={r['mean_delta_h']}")
    print("\n--- Ablations (A1-A7, F02-F12, N=11) ---")
    for r in rep["ablation_study_a1_to_a7"]["summary"]:
        print(f"  {r['ablation']:26s} top1={r['top1']} mrr={r['mrr']} cost={r['mean_cost']} fc_rate={r['sim_false_closure_rate']}")
    print("\n--- Non-Circular Active Obs (EMPIRICAL_CALIB, calib=60, test=40) ---")
    for r in rep["non_circular_active_observability"]["empirical_calib"]["summary"]:
        print(f"  {r['strategy']:22s} top1={r['top1_after']} top3={r['top3_after']} mrr={r['mrr_after']} dH={r['mean_delta_h']} ecost={r['mean_est_cost']} scost={r['mean_shifted_cost']} brier={r['mean_brier']} h_up={r['entropy_increased_count']} hc_err={r['high_conf_wrong_count']}")
    print("\n--- Non-Circular Holm-Bonferroni (EMPIRICAL_CALIB vs IG_OVER_COST) ---")
    for k, v in rep["non_circular_active_observability"]["empirical_calib"]["paired_stats"].items():
        print(f"  {k}: d={v['cohens_d']} r={v['rank_biserial_r']} raw_p={v['holm_bonferroni']['raw_p']} adj_p={v['holm_bonferroni']['adjusted_p']} sig={v['holm_bonferroni']['significant']}")
    print("\n--- Historical Phase 12 Holm-Bonferroni ---")
    for k, v in rep["historical_phase12_holm_bonferroni"].items():
        print(f"  {k}: raw_p={v['raw_p']} adj_p={v['adjusted_p']} sig={v['significant']}")
    print("\n--- Remediation Simulation ---")
    print(" ", rep["remediation_simulation_evaluation"]["summary"])
