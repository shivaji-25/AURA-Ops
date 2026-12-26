from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .base import EvaluationStatus, InvariantEvaluationResult


class EvaluationStrategy(StrEnum):
    OPERATIONAL_ONLY = "OPERATIONAL_ONLY"
    BEHAVIORAL_ONLY = "BEHAVIORAL_ONLY"
    COMBINED = "COMBINED"
    COMBINED_WITH_ACTIVE_OBS = "COMBINED_WITH_ACTIVE_OBS"


@dataclass(frozen=True)
class BehavioralMetricsSummary:
    strategy: str
    precision: float | None
    recall: float | None
    f1_score: float | None
    false_positive_rate: float | None
    evaluation_coverage: float
    insufficient_evidence_rate: float
    total_evaluations: int
    provenance: str = "UNVALIDATED_NO_GROUND_TRUTH"


def compute_behavioral_evaluation_metrics(
    *,
    y_true: list[bool],
    y_pred: list[bool],
    results: list[InvariantEvaluationResult] | None = None,
    strategy: EvaluationStrategy = EvaluationStrategy.BEHAVIORAL_ONLY,
) -> BehavioralMetricsSummary:
    """Compute detection quality metrics strictly from labeled ground-truth lists."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length.")
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)

    prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = round(2 * prec * rec / (prec + rec), 4) if (prec is not None and rec is not None and (prec + rec) > 0) else None
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else None

    if results:
        total = len(results)
        evaluated = sum(1 for r in results if r.status in (EvaluationStatus.PASSED, EvaluationStatus.FAILED))
        insuff = sum(1 for r in results if r.status == EvaluationStatus.INSUFFICIENT_EVIDENCE)
        cov = round(evaluated / total, 4) if total > 0 else 0.0
        insuff_rate = round(insuff / total, 4) if total > 0 else 0.0
    else:
        total = len(y_true)
        cov = 1.0 if total > 0 else 0.0
        insuff_rate = 0.0

    return BehavioralMetricsSummary(
        strategy=strategy.value,
        precision=prec,
        recall=rec,
        f1_score=f1,
        false_positive_rate=fpr,
        evaluation_coverage=cov,
        insufficient_evidence_rate=insuff_rate,
        total_evaluations=total,
        provenance="LABELED_GROUND_TRUTH" if y_true else "UNVALIDATED_NO_GROUND_TRUTH",
    )
