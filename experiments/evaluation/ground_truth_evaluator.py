from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from experiments.config.labels import get_ground_truth_for_evaluation_only
from experiments.evaluation.ranking_evaluator import compute_tie_aware_rank, rank_belief_distribution


@dataclass(frozen=True)
class PostHocEvaluation:
    """Result of comparing an already-computed prediction against hidden ground truth."""

    scenario_id: str
    ground_truth_fault: str
    ground_truth_service: str
    is_baseline_known_defect: bool
    ground_truth_rank_v1_1: float | None
    ground_truth_rank_v1_0: float | None
    ground_truth_rank_before_diag: float | None
    ground_truth_rank_after_diag: float | None
    top1_exact_match: bool | None
    unknown_cause_predicted: bool
    detection_hit: bool | None


def evaluate_prediction_post_hoc(
    *,
    scenario_id: str,
    ranked_candidates_v1_1: list[dict[str, Any]],
    ranked_candidates_v1_0: list[dict[str, Any]] | None = None,
    predicted_root_cause: str | None,
    predicted_service: str | None,
    initial_beliefs: Mapping[str, float] | None = None,
    final_beliefs: Mapping[str, float] | None = None,
    any_anomaly_detected: bool | None = None,
    label_override: tuple[str, str] | None = None,
) -> PostHocEvaluation:
    """STRICT post-hoc evaluator — ONLY place where `labels.py` is read during scoring.

    `label_override` exists solely for automated label-flip regression tests confirming
    predictions never depend on labels.
    """
    if label_override is not None:
        gt_fault, gt_svc = label_override
        is_baseline = False
    else:
        gt = get_ground_truth_for_evaluation_only(scenario_id)
        gt_fault, gt_svc, is_baseline = gt.ground_truth_fault, gt.ground_truth_service, gt.is_baseline_known_defect

    rank_v1_1 = compute_tie_aware_rank(
        ranked_candidates_v1_1, ground_truth_fault=gt_fault, ground_truth_service=gt_svc
    )
    rank_v1_0 = (
        compute_tie_aware_rank(ranked_candidates_v1_0, ground_truth_fault=gt_fault, ground_truth_service=gt_svc)
        if ranked_candidates_v1_0 is not None
        else None
    )
    rank_before = (
        rank_belief_distribution(initial_beliefs, ground_truth_fault=gt_fault, ground_truth_service=gt_svc)
        if initial_beliefs
        else None
    )
    rank_after = (
        rank_belief_distribution(final_beliefs, ground_truth_fault=gt_fault, ground_truth_service=gt_svc)
        if final_beliefs
        else None
    )

    is_unknown = predicted_root_cause in (None, "UNKNOWN_CAUSE")
    if gt_fault == "NORMAL_BASELINE":
        top1_match = None
        det_hit = (not any_anomaly_detected) if any_anomaly_detected is not None else None
    else:
        top1_match = bool(
            (not is_unknown)
            and predicted_root_cause == gt_fault
            and predicted_service == gt_svc
            and rank_v1_1 == 1.0
        )
        det_hit = bool(any_anomaly_detected) if any_anomaly_detected is not None else None

    return PostHocEvaluation(
        scenario_id=scenario_id,
        ground_truth_fault=gt_fault,
        ground_truth_service=gt_svc,
        is_baseline_known_defect=is_baseline,
        ground_truth_rank_v1_1=rank_v1_1,
        ground_truth_rank_v1_0=rank_v1_0,
        ground_truth_rank_before_diag=rank_before,
        ground_truth_rank_after_diag=rank_after,
        top1_exact_match=top1_match,
        unknown_cause_predicted=is_unknown,
        detection_hit=det_hit,
    )
