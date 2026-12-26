from __future__ import annotations

from typing import Any

from experiments.config.phase12d_schema import Phase12DDatasetRecord

_FORBIDDEN_LABEL_KEYS = frozenset({"ground_truth_fault", "ground_truth_service", "ground_truth"})


def validate_no_label_fields(payload: dict[str, Any], *, context_name: str = "prediction_input") -> None:
    """Assert zero ground-truth label keys leak into prediction inputs or fixtures."""
    bad = sorted(_FORBIDDEN_LABEL_KEYS.intersection(payload.keys()))
    if bad:
        raise ValueError(f"Label leakage detected in {context_name}: forbidden keys {bad}")


def validate_dataset_record(record: Phase12DDatasetRecord) -> list[str]:
    """Validate scientific consistency rules on an exported Phase 12D dataset record."""
    issues: list[str] = []
    if record.probe_count != len(record.selected_probes):
        issues.append(f"{record.scenario_id}: probe_count mismatch ({record.probe_count} != {len(record.selected_probes)})")
    if record.initial_entropy is not None and record.final_entropy is not None and record.entropy_reduction is not None:
        expected_dh = round(record.initial_entropy - record.final_entropy, 6)
        if abs(record.entropy_reduction - expected_dh) > 1e-4:
            issues.append(
                f"{record.scenario_id}: entropy_reduction mismatch ({record.entropy_reduction} != {expected_dh})"
            )
    if record.ground_truth_rank is not None and record.ground_truth_rank < 1.0:
        issues.append(f"{record.scenario_id}: invalid ground_truth_rank < 1.0 ({record.ground_truth_rank})")
    if record.details.get("is_real_execution") is True:
        issues.append(f"{record.scenario_id}: SIMULATION_ONLY violation — is_real_execution=True")
    if record.ground_truth_fault == "NORMAL_BASELINE" and record.ground_truth_rank is not None:
        issues.append(f"{record.scenario_id}: NORMAL_BASELINE must have ground_truth_rank=None")
    return issues
