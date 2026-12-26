from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter


@dataclass(frozen=True)
class EvaluationMetrics:
    detector_name: str
    precision: float | None
    recall: float | None
    f1_score: float | None
    false_positive_rate: float | None
    tp: int
    fp: int
    tn: int
    fn: int
    execution_ms: float | None = None


def evaluate_predictions(
    *,
    detector_name: str,
    y_true: list[bool],
    y_pred: list[bool],
    execution_ms: float | None = None,
) -> EvaluationMetrics:
    """Compute precision, recall, F1, and FPR against labeled ground truth.

    Returns None for undefined ratios (zero denominator) instead of fabricating values.
    """
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length.")
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if (precision is not None and recall is not None and (precision + recall) > 0)
        else None
    )
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else None
    return EvaluationMetrics(
        detector_name=detector_name,
        precision=precision,
        recall=recall,
        f1_score=f1,
        false_positive_rate=fpr,
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        execution_ms=execution_ms,
    )


def time_callable_ms(fn):
    start = perf_counter()
    result = fn()
    return result, round((perf_counter() - start) * 1000.0, 3)
