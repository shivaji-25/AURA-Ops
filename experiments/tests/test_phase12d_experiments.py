"""Comprehensive Phase 12D validation tests (zero leakage, genuine RCA, safety, datasets)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from experiments.adapters.remediation_adapter import run_simulated_remediation_workflow
from experiments.config.phase12d_schema import ExecutionMode, ExperimentScenarioInput
from experiments.evaluation import (
    compute_tie_aware_rank,
    evaluate_prediction_post_hoc,
    rank_belief_distribution,
    validate_dataset_record,
    validate_no_label_fields,
)
from experiments.fixtures import FIXTURE_SCENARIO_PAYLOADS
from experiments.runners.experiment_runner import (
    _execute_single_phase12d_scenario,
    export_phase12d_datasets,
    run_phase12d_suite,
)
from experiments.runners.restoration_checker import verify_environment_restoration
from experiments.runners.workload_runner import run_f01_steady_baseline
from experiments.scenarios.phase12d_inputs import build_phase12d_scenario_inputs


def test_scenario_input_forbids_ground_truth_and_destructive() -> None:
    inputs = build_phase12d_scenario_inputs()
    assert len(inputs) == 12
    for sc in inputs:
        d = sc.model_dump()
        validate_no_label_fields(d, context_name=sc.scenario_id)
        assert "ground_truth_fault" not in d
        assert "ground_truth_service" not in d

    base = inputs[1].model_dump()
    with pytest.raises(ValidationError):
        ExperimentScenarioInput(**base, ground_truth_fault="CPU_SATURATION")  # type: ignore[call-arg]

    base["is_destructive"] = True
    with pytest.raises(ValidationError, match="Destructive"):
        ExperimentScenarioInput(**base)

    for sid, fx in FIXTURE_SCENARIO_PAYLOADS.items():
        validate_no_label_fields(fx.__dict__, context_name=f"fixture:{sid}")


def test_predictions_are_byte_identical_when_ground_truth_labels_flip() -> None:
    inputs = {s.scenario_id: s for s in build_phase12d_scenario_inputs(random_seed=99)}
    r_true = _execute_single_phase12d_scenario(
        inputs["F06"], run_id="LEAK-A", incident_id=10, label_override=("DB_POOL_EXHAUSTION", "booking-service")
    )
    r_flipped = _execute_single_phase12d_scenario(
        inputs["F06"], run_id="LEAK-A", incident_id=10, label_override=("CPU_SATURATION", "payment-service")
    )
    assert r_true.predicted_root_cause == r_flipped.predicted_root_cause
    assert r_true.predicted_service == r_flipped.predicted_service
    # Strip wall-clock detected_at timestamps before byte-identity comparison
    def _strip_ts(d: dict) -> dict:
        import copy
        c = copy.deepcopy(d)
        for m in c.get("per_metric", {}).values():
            for info in m.values():
                info.pop("detected_at", None)
        return c
    assert _strip_ts(r_true.detection_result) == _strip_ts(r_flipped.detection_result)
    assert r_true.selected_probes == r_flipped.selected_probes
    assert r_true.initial_entropy == r_flipped.initial_entropy
    assert r_true.final_entropy == r_flipped.final_entropy
    assert r_true.simulated_recovery_status == r_flipped.simulated_recovery_status
    assert r_true.details["top_5_candidates"] == r_flipped.details["top_5_candidates"]
    # Post-hoc rank MUST differ cleanly when labels flip
    assert r_true.ground_truth_rank != r_flipped.ground_truth_rank


def test_tie_aware_rank_missing_and_unknown_cause() -> None:
    tied = [
        {"cause_category": "DOWNSTREAM_LATENCY", "service_name": "catalog-service", "raw_score": 0.50},
        {"cause_category": "NETWORK_DELAY", "service_name": "catalog-service", "raw_score": 0.50},
        {"cause_category": "CPU_SATURATION", "service_name": "catalog-service", "raw_score": 0.20},
    ]
    assert compute_tie_aware_rank(tied, ground_truth_fault="NETWORK_DELAY", ground_truth_service="catalog-service") == 1.5
    assert compute_tie_aware_rank(tied, ground_truth_fault="CPU_SATURATION", ground_truth_service="catalog-service") == 3.0
    assert compute_tie_aware_rank(tied, ground_truth_fault="APP_EXCEPTION", ground_truth_service="payment-service") is None
    assert compute_tie_aware_rank([], ground_truth_fault="CPU_SATURATION", ground_truth_service="catalog-service") is None
    assert compute_tie_aware_rank(
        [{"cause_category": "UNKNOWN_CAUSE", "service_name": "catalog-service", "raw_score": 0.0}],
        ground_truth_fault="CPU_SATURATION",
        ground_truth_service="catalog-service",
    ) is None

    b_rank = rank_belief_distribution(
        {"A:svc": 0.4, "B:svc": 0.4, "C:svc": 0.2},
        ground_truth_fault="B",
        ground_truth_service="svc",
    )
    assert b_rank == 1.5


def test_genuine_rca_active_diagnostics_cost_and_simulation_only() -> None:
    records, rest = run_phase12d_suite(run_id="P12D-UNIT", include_live_f01=False, check_restoration=False)
    assert rest["post_status"] == "SKIPPED_OFFLINE"
    assert len(records) == 11  # F02..F12
    by_id = {r.scenario_id: r for r in records}

    # Genuine RCA ran both ranker-v1.1 and ranker-v1.0
    for sid in ("F02", "F03", "F05", "F06", "F07", "F08", "F09", "F10", "F11", "F12"):
        r = by_id[sid]
        assert r.details["rca_analysis_id"].startswith("RCA-")
        assert r.details["ranking_version"] in ("ranker-v1.0", "ranker-v1.1")
        assert r.details["is_real_execution"] is False
        assert r.details["remediation"]["is_real_execution"] is False
        assert r.details["remediation"]["resolves_real_incident"] is False
        assert validate_dataset_record(r) == []

    # F10 & F11 catch HTTP 200 behavioral violations cleanly
    assert by_id["F10"].behavioral_status == "FAILED"
    assert by_id["F11"].behavioral_status == "FAILED"
    assert by_id["F11"].details["remediation"]["escalation_required"] is True

    # F12 registers all 9 probes, excludes LIKELIHOOD_UNAVAILABLE behavioral probes from IG, records cost
    f12 = by_id["F12"]
    assert f12.details["total_registered_probes"] == 9
    excl_reasons = {e["exclusion_reason"] for e in f12.details["excluded_probes"]}
    assert "LIKELIHOOD_UNAVAILABLE" in excl_reasons
    assert f12.details["likelihood_provenance"] == "EXPERT_PRIOR"
    assert f12.measured_overhead is not None
    assert "latency_ms" in f12.measured_overhead

    # Verify JSON/CSV export separates replay dataset cleanly
    with tempfile.TemporaryDirectory() as tmp:
        paths = export_phase12d_datasets(records, out_dir=Path(tmp))
        assert "replay_json" in paths and "replay_csv" in paths
        assert "live_json" not in paths
        parsed = json.loads(paths["replay_json"].read_text(encoding="utf-8"))
        assert len(parsed) == 11
        assert "ground_truth_rank" in parsed[0]
        assert "configuration_version" in parsed[0]


def test_simulation_only_sod_blocks_self_approval_on_high_risk() -> None:
    res = run_simulated_remediation_workflow(
        incident_id=42,
        target_service="payment-service",
        predicted_top_cause="APP_EXCEPTION",
        rca_analysis_id="RCA-TEST",
        evidence_coverage=0.8,
        normalized_entropy=0.3,
        has_behavioral_violation=False,
        requested_by="same-user",
        approver_id="same-user",
    )
    assert res.is_real_execution is False
    assert res.resolves_real_incident is False
    if res.risk_level in ("HIGH", "CRITICAL"):
        assert res.sod_passed is False
        assert res.approval_status == "BLOCKED"
        assert res.escalation_required is True


def test_workload_timeout_abort_and_restoration_checker_failure() -> None:
    # Force immediate max_duration abort without touching network
    with patch("experiments.runners.workload_runner._http_get_timed", return_value=(200, 10.0)), \
         patch("experiments.runners.workload_runner.time.sleep", return_value=None):
        wl = run_f01_steady_baseline(max_duration_sec=0.0, warmup_requests=4, steady_requests=4)
        assert wl.aborted is True
        assert wl.abort_reason == "MAX_DURATION_REACHED_DURING_WARMUP"

    # Restoration checker honestly reports FAILED_RESTORATION when endpoints fail
    with patch("experiments.runners.restoration_checker._http_status", return_value=(503, "")):
        chk = verify_environment_restoration(check_docker=False)
        assert chk.all_passed is False
        assert chk.status == "FAILED_RESTORATION"
