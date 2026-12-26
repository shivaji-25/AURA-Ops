from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class DescriptiveStats:
    n: int
    mean: float | None
    median: float | None
    std: float | None
    iqr: float | None
    p50: float | None
    p95: float | None


def describe(values: Sequence[float]) -> DescriptiveStats:
    arr = np.asarray(list(values), dtype=float)
    arr = arr[~np.isnan(arr)]
    n = int(arr.size)
    if n == 0:
        return DescriptiveStats(0, None, None, None, None, None, None)
    q25, q50, q75, q95 = np.percentile(arr, [25, 50, 75, 95])
    return DescriptiveStats(
        n=n,
        mean=round(float(np.mean(arr)), 4),
        median=round(float(q50), 4),
        std=round(float(np.std(arr, ddof=1)) if n > 1 else 0.0, 4),
        iqr=round(float(q75 - q25), 4),
        p50=round(float(q50), 4),
        p95=round(float(q95), 4),
    )


def paired_bootstrap_ci(
    a: Sequence[float],
    b: Sequence[float],
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, float | None]:
    """Paired bootstrap 95% confidence interval for mean(a - b)."""
    if len(a) != len(b) or len(a) < 2:
        return {"mean_diff": None, "ci_low": None, "ci_high": None, "n": len(a)}
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, diff.size, size=(n_boot, diff.size))
    boot_means = diff[idx].mean(axis=1)
    lo, hi = np.percentile(boot_means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "mean_diff": round(float(np.mean(diff)), 4),
        "ci_low": round(float(lo), 4),
        "ci_high": round(float(hi), 4),
        "n": int(diff.size),
    }


def wilcoxon_paired_test(a: Sequence[float], b: Sequence[float]) -> dict[str, float | str | None]:
    """Non-parametric Wilcoxon signed-rank test on paired samples (handles all-zero diffs safely)."""
    if len(a) != len(b) or len(a) < 5:
        return {"statistic": None, "p_value": None, "status": "INSUFFICIENT_DATA"}
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    if np.allclose(diff, 0.0):
        return {"statistic": 0.0, "p_value": 1.0, "status": "IDENTICAL_SAMPLES"}
    stat, p_val = stats.wilcoxon(diff, zero_method="wilcox")
    return {"statistic": round(float(stat), 4), "p_value": round(float(p_val), 6), "status": "OK"}
