"""Unit tests for Phase 12 scientific research evaluation metrics & statistics."""

from __future__ import annotations

import pytest

from research.evaluation.metrics import (
    compute_binary_metrics,
    compute_brier_score,
    compute_rank_with_ties,
    compute_rca_summary,
    relative_entropy_reduction,
)
from research.evaluation.statistical_analysis import describe, paired_bootstrap_ci, wilcoxon_paired_test


def test_binary_metrics_and_zero_denominators() -> None:
    m = compute_binary_metrics([True, True, False, False], [True, False, True, False])
    assert (m.tp, m.fp, m.fn, m.tn) == (1, 1, 1, 1)
    assert m.precision == 0.5 and m.recall == 0.5 and m.f1 == 0.5 and m.accuracy == 0.5

    # All-negative -> undefined precision/recall/F1 must return None, NOT 0.0
    m_zero = compute_binary_metrics([False, False], [False, False])
    assert m_zero.precision is None and m_zero.recall is None and m_zero.f1 is None
    assert m_zero.fpr == 0.0 and m_zero.accuracy == 1.0


def test_rca_rank_ties_brier_and_relative_entropy() -> None:
    scores = {"a": 0.5, "b": 0.5, "c": 0.2}
    assert compute_rank_with_ties(scores, "a", mode="optimistic") == 1.0
    assert compute_rank_with_ties(scores, "a", mode="pessimistic") == 2.0
    assert compute_rank_with_ties(scores, "a", mode="average") == 1.5
    assert compute_rank_with_ties(scores, "missing") is None

    s = compute_rca_summary([1.0, 2.0, None])
    assert s["top1"] == 0.3333 and s["top3"] == 0.6667 and s["coverage"] == 0.6667

    assert compute_brier_score({"a": 1.0, "b": 0.0}, "a") == 0.0
    assert relative_entropy_reduction(0.0, 0.5) is None
    assert relative_entropy_reduction(4.0, 2.0) == 0.5


def test_statistical_helpers_reproducibility() -> None:
    d = describe([1.0, 2.0, 3.0, 4.0, 5.0])
    assert d.mean == 3.0 and d.median == 3.0 and d.iqr == 2.0

    ci1 = paired_bootstrap_ci([2, 3, 4, 5, 6], [1, 2, 3, 4, 5], seed=7)
    ci2 = paired_bootstrap_ci([2, 3, 4, 5, 6], [1, 2, 3, 4, 5], seed=7)
    assert ci1 == ci2
    assert ci1["mean_diff"] == 1.0

    w_eq = wilcoxon_paired_test([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    assert w_eq["p_value"] == 1.0 and w_eq["status"] == "IDENTICAL_SAMPLES"
    w_small = wilcoxon_paired_test([1, 2], [2, 3])
    assert w_small["status"] == "INSUFFICIENT_DATA"
