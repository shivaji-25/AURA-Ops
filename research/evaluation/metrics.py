from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class BinaryClassificationMetrics:
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float | None
    recall: float | None
    f1: float | None
    fpr: float | None
    accuracy: float | None


def compute_binary_metrics(y_true: Sequence[bool], y_pred: Sequence[bool]) -> BinaryClassificationMetrics:
    """Compute confusion matrix and binary classification metrics (None for undefined denominators)."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length.")
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    total = tp + fp + fn + tn

    prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = round(2 * prec * rec / (prec + rec), 4) if (prec is not None and rec is not None and (prec + rec) > 0) else None
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else None
    acc = round((tp + tn) / total, 4) if total > 0 else None
    return BinaryClassificationMetrics(tp, fp, fn, tn, prec, rec, f1, fpr, acc)


def compute_rank_with_ties(scores: dict[str, float], ground_truth: str, *, mode: str = "average") -> float | None:
    """Return 1-based rank of ground_truth in descending score order (supports conservative/average ties)."""
    if ground_truth not in scores:
        return None
    gt_score = round(scores[ground_truth], 9)
    strictly_better = sum(1 for v in scores.values() if round(v, 9) > gt_score)
    tied = sum(1 for v in scores.values() if round(v, 9) == gt_score)
    if mode == "optimistic":
        return float(strictly_better + 1)
    if mode == "pessimistic":
        return float(strictly_better + tied)
    return float(strictly_better + (tied + 1) / 2.0)


def compute_rca_summary(ranks: Sequence[float | None]) -> dict[str, float | int | None]:
    valid = [r for r in ranks if r is not None]
    n = len(ranks)
    if n == 0:
        return {"n": 0, "top1": None, "top3": None, "mrr": None, "coverage": 0.0}
    top1 = sum(1 for r in valid if r <= 1.0) / n
    top3 = sum(1 for r in valid if r <= 3.0) / n
    mrr = sum(1.0 / r for r in valid if r > 0) / n
    return {
        "n": n,
        "top1": round(top1, 4),
        "top3": round(top3, 4),
        "mrr": round(mrr, 4),
        "coverage": round(len(valid) / n, 4),
    }


def compute_brier_score(beliefs: dict[str, float], ground_truth: str) -> float | None:
    if not beliefs or ground_truth not in beliefs:
        return None
    return round(
        sum(((p - (1.0 if k == ground_truth else 0.0)) ** 2) for k, p in beliefs.items()),
        6,
    )


def relative_entropy_reduction(h_init: float, h_final: float) -> float | None:
    if h_init <= 0.0 or math.isnan(h_init) or math.isnan(h_final):
        return None
    return round((h_init - h_final) / h_init, 6)
