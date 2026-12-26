"""Comprehensive Phase 12E automated tests (metrics, non-circularity, baselines, ablations, stats, SVGs)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from research.ablations import ABLATION_IDS, run_ablation_study
from research.baselines import BASELINE_IDS, run_rca_baselines
from research.datasets import (
    generate_split_trials,
    learn_empirical_likelihoods,
    validate_experiment_json_file,
)
from research.evaluation.active_obs_eval import run_non_circular_active_obs_evaluation
from research.evaluation.behavioral_eval import run_behavioral_invariant_evaluation
from research.evaluation.detection_eval import run_detection_ml_evaluation
from research.evaluation.remediation_eval import run_remediation_simulation_evaluation
from research.statistics.tests import (
    cohens_d_paired,
    holm_bonferroni_adjust,
    mcnemar_exact_test,
    rank_biserial_effect_size,
)
from research.visualization import write_bar_chart_svg, write_confusion_matrix_svg


def test_dataset_validator_excludes_legacy_and_detects_duplicates() -> None:
    p11 = Path("experiments/results/RUN-A6592069.json")
    notice = Path("experiments/results/RUN-A6592069_VALIDITY_NOTICE.json")
    rep = validate_experiment_json_file(p11, validity_notice_path=notice)
    assert rep.valid_for_rca_evaluation is False
    assert any("legacy_hardcoded_rank_1" in w for w in rep.leakage_warnings)

    with tempfile.TemporaryDirectory() as tmp:
        dup_path = Path(tmp) / "dup.json"
        dup_path.write_text(
            json.dumps(
                [
                    {
                        "run_id": "R1", "experiment_id": "SAME-1", "scenario_id": "F02",
                        "execution_mode": "TELEMETRY_REPLAY", "random_seed": 42,
                        "timestamp_utc": "2026-12-26T00:00:00+00:00", "target_service": "catalog-service",
                        "ground_truth_fault": "CPU_SATURATION", "ground_truth_service": "catalog-service",
                        "configuration_version": "v1", "evidence_references": ["ev://1"],
                    },
                    {
                        "run_id": "R1", "experiment_id": "SAME-1", "scenario_id": "F02",
                        "execution_mode": "TELEMETRY_REPLAY", "random_seed": 42,
                        "timestamp_utc": "BAD-TS", "target_service": "catalog-service",
                        "ground_truth_fault": "CPU_SATURATION", "ground_truth_service": "catalog-service",
                        "configuration_version": "v1", "evidence_references": [],
                    },
                ]
            ),
            encoding="utf-8",
        )
        r_dup = validate_experiment_json_file(dup_path)
        assert "SAME-1" in r_dup.duplicate_experiment_ids
        assert len(r_dup.invalid_timestamps) == 1
        assert len(r_dup.missing_evidence_refs) == 1


def test_holm_bonferroni_mcnemar_and_effect_sizes() -> None:
    adj = holm_bonferroni_adjust(
        {"NO_ADDITIONAL_PROBES": 0.000045, "RANDOM": 0.026133, "ALWAYS_ON": 0.041559, "FIXED_ORDER": 0.085801, "IG_ONLY": 0.285049, "COST_ONLY": 0.421122},
        alpha=0.05,
    )
    assert adj["NO_ADDITIONAL_PROBES"]["adjusted_p"] == 0.00027
    assert adj["NO_ADDITIONAL_PROBES"]["significant"] is True
    assert adj["RANDOM"]["adjusted_p"] == 0.130665
    assert adj["RANDOM"]["significant"] is False
    assert adj["ALWAYS_ON"]["adjusted_p"] == 0.166236
    assert adj["ALWAYS_ON"]["significant"] is False

    mc = mcnemar_exact_test([True, True, False, False], [True, False, False, False])
    assert mc["a_only"] == 1 and mc["b_only"] == 0 and mc["discordant"] == 1
    assert cohens_d_paired([2, 3, 4, 5], [1, 2, 3, 4]) == 0.0
    assert rank_biserial_effect_size([2, 3, 4, 5], [1, 2, 3, 4]) == 1.0


def test_non_circular_generator_splits_and_empirical_learning() -> None:
    calib = generate_split_trials(split="calib", n_trials=20, seed=101)
    test = generate_split_trials(split="test", n_trials=15, seed=10101)
    assert {t.trial_id for t in calib}.isdisjoint({t.trial_id for t in test})
    lm = learn_empirical_likelihoods(calib)
    assert lm.provenance == "EMPIRICALLY_ESTIMATED_SYNTHETIC_CALIB"
    dist = lm.get_likelihoods("probe_service_health", "SERVICE_UNAVAILABLE:booking-service")
    assert dist is not None and abs(sum(dist.values()) - 1.0) < 1e-6


def test_detection_ml_baselines_and_ablations_run_cleanly() -> None:
    det = run_detection_ml_evaluation(seed=77)
    assert len(det["summary"]) == 5
    by_name = {r["detector"]: r for r in det["summary"]}
    # Stabilized Z-score should have <= FPR than naive unstabilized Z-score on idle-to-active stress cases
    assert by_name["STABILIZED_ZSCORE_V1_1"]["fpr"] <= by_name["ORIGINAL_ZSCORE_NAIVE"]["fpr"]

    bsl = run_rca_baselines(random_seed=42, include_scenarios=("F02", "F06", "F10", "F11"))
    assert tuple(r["baseline"] for r in bsl["summary"]) == BASELINE_IDS

    abl = run_ablation_study(random_seed=42)
    assert tuple(r["ablation"] for r in abl["summary"]) == ABLATION_IDS
    abl_map = {r["ablation"]: r for r in abl["summary"]}
    assert abl_map["A4_NO_PROGRESSIVE_VERIFY"]["sim_false_closure_rate"] > abl_map["A1_COMPLETE"]["sim_false_closure_rate"]


def test_active_obs_behavioral_remediation_and_svg_export() -> None:
    ao = run_non_circular_active_obs_evaluation(n_calib=15, n_test=10, budget_probes=2, seed=99)
    assert len(ao["expert_prior"]["summary"]) == 7
    assert len(ao["empirical_calib"]["summary"]) == 7

    beh = run_behavioral_invariant_evaluation()
    assert beh["total_invariants"] == 11
    assert beh["live_coverage"]["conclusive"] == 1

    rem = run_remediation_simulation_evaluation()
    assert rem["summary"]["false_closure_rate_with_verify"] == 0.0
    assert rem["summary"]["sod_self_approval_blocked"] is True
    assert all(s["is_real_execution"] is False for s in rem["per_scenario"])

    with tempfile.TemporaryDirectory() as tmp:
        p1 = Path(tmp) / "bar.svg"
        p2 = Path(tmp) / "cm.svg"
        write_bar_chart_svg(p1, title="T", subtitle="S", y_label="Y", labels=["A", "B"], values=[0.4, 0.8])
        write_confusion_matrix_svg(p2, title="CM", subtitle="S", matrices=[("D1", 5, 1, 2, 7)])
        assert "<svg" in p1.read_text(encoding="utf-8")
        assert "<svg" in p2.read_text(encoding="utf-8")
