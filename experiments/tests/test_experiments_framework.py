"""Unit tests for the Phase 11 experiments framework (safety, isolation, no destructive faults)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from experiments.config.schema import ExperimentScenario, ResourceLimits, ScenarioClassification
from experiments.runners.experiment_runner import export_results, run_all_scenarios
from experiments.scenarios.catalog import ScenarioRegistry


def test_scenario_registry_covers_f01_to_f12_and_blocks_destructive() -> None:
    reg = ScenarioRegistry()
    all_sc = reg.list_all()
    assert len(all_sc) == 12
    assert {s.scenario_id for s in all_sc} == {f"F{i:02d}" for i in range(1, 13)}

    with pytest.raises(ValueError, match="Unknown"):
        reg.get("F99")

    with pytest.raises(ValueError, match="prohibited"):
        ExperimentScenario(
            scenario_id="F98", name="Bad", description="Bad",
            target_service="mysql-db", ground_truth_fault="DROP_DB",
            classification=ScenarioClassification.BLOCKED,
            expected_observation="none", preconditions=(),
            cleanup_procedure="none", abort_conditions=(),
            is_destructive=True,
        ).validate()

    with pytest.raises(ValueError, match="single-worker"):
        ResourceLimits(max_concurrent_workers=4).validate()


def test_runner_fixture_suite_and_export_integrity() -> None:
    recs = run_all_scenarios(run_id="TEST-RUN", include_live_f01=False)
    assert len(recs) == 11  # F02..F12
    by_id = {r.scenario_id: r for r in recs}

    # F10 & F11 confirm HTTP 200 + NORMAL infra behavioral invariant failures
    assert by_id["F10"].behavioral_status == "FAILED"
    assert by_id["F11"].behavioral_status == "FAILED"

    # F12 confirms positive uncertainty reduction with honest EXPERT_PRIOR provenance
    assert by_id["F12"].entropy_reduction_bits is not None
    assert by_id["F12"].entropy_reduction_bits > 0
    assert by_id["F12"].provenance == "EXPERT_PRIOR_SIMULATION"

    # Export JSON & CSV cleanly
    with tempfile.TemporaryDirectory() as tmp:
        jp, cp = export_results(recs, out_dir=Path(tmp))
        assert jp.exists() and cp.exists()
        assert jp.stat().st_size > 100
        assert cp.stat().st_size > 100
