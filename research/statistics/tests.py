from __future__ import annotations

import math
from typing import Mapping, Sequence

import numpy as np
from scipy import stats


def holm_bonferroni_adjust(p_values: Mapping[str, float | None], *, alpha: float = 0.05) -> dict[str, dict[str, float | bool | None]]:
    """Apply Holm-Bonferroni step-down family-wise error rate correction.

    Preserves `None` entries without dropping keys from the output map.
    """
    valid = [(k, float(p)) for k, p in p_values.items() if p is not None and not math.isnan(float(p))]
    m = len(valid)
    out: dict[str, dict[str, float | bool | None]] = {
        k: {"raw_p": None, "adjusted_p": None, "significant": None, "rank": None}
        for k in p_values
    }
    if m == 0:
        return out

    valid.sort(key=lambda kv: kv[1])
    running_max = 0.0
    for idx, (k, p_raw) in enumerate(valid):
        factor = m - idx
        adj = min(1.0, p_raw * factor)
        running_max = max(running_max, adj)
        out[k] = {
            "raw_p": round(p_raw, 6),
            "adjusted_p": round(running_max, 6),
            "significant": bool(running_max < alpha),
            "rank": idx + 1,
        }
    return out


def mcnemar_exact_test(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> dict[str, float | int | str | None]:
    """Exact binomial McNemar test on paired binary accuracy outcomes."""
    if len(a_correct) != len(b_correct):
        raise ValueError("Paired sequences must have identical length.")
    b01 = sum(1 for a, b in zip(a_correct, b_correct) if a and not b)  # A wins
    b10 = sum(1 for a, b in zip(a_correct, b_correct) if not a and b)  # B wins
    n_disc = b01 + b10
    if n_disc == 0:
        return {"a_only": 0, "b_only": 0, "discordant": 0, "p_value": 1.0, "status": "IDENTICAL_SAMPLES"}
    res = stats.binomtest(k=min(b01, b10), n=n_disc, p=0.5, alternative="two-sided")
    return {
        "a_only": b01,
        "b_only": b10,
        "discordant": n_disc,
        "p_value": round(float(res.pvalue), 6),
        "status": "OK",
    }


def cohens_d_paired(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Paired Cohen's d = mean(a - b) / std(a - b)."""
    if len(a) != len(b) or len(a) < 2:
        return None
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    sd = float(np.std(diff, ddof=1))
    if sd <= 1e-12:
        return 0.0
    return round(float(np.mean(diff) / sd), 4)


def rank_biserial_effect_size(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Non-parametric matched-pairs rank-biserial correlation r = (W+ - W-) / (W+ + W-)."""
    if len(a) != len(b) or len(a) < 2:
        return None
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    nz = diff[~np.isclose(diff, 0.0)]
    if nz.size == 0:
        return 0.0
    ranks = stats.rankdata(np.abs(nz))
    w_pos = float(np.sum(ranks[nz > 0]))
    w_neg = float(np.sum(ranks[nz < 0]))
    denom = w_pos + w_neg
    if denom <= 0.0:
        return 0.0
    return round((w_pos - w_neg) / denom, 4)
