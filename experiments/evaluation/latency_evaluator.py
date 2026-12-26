from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LatencyBreakdown:
    count: int
    min_ms: float | None
    mean_ms: float | None
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def summarize_latencies_ms(samples_ms: list[float]) -> LatencyBreakdown:
    if not samples_ms:
        return LatencyBreakdown(count=0, min_ms=None, mean_ms=None, p50_ms=None, p95_ms=None, max_ms=None)
    ordered = sorted(float(x) for x in samples_ms)
    return LatencyBreakdown(
        count=len(ordered),
        min_ms=round(ordered[0], 2),
        mean_ms=round(sum(ordered) / len(ordered), 2),
        p50_ms=round(_percentile(ordered, 50.0), 2),
        p95_ms=round(_percentile(ordered, 95.0), 2),
        max_ms=round(ordered[-1], 2),
    )
