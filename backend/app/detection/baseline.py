from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from .base import QualityStatus

CONFIGURABLE_WINDOWS_MINUTES = (5, 15, 30, 60)


@dataclass(frozen=True)
class BaselineStats:
    service_name: str
    metric_name: str
    window_minutes: int
    version: str
    status: QualityStatus
    count: int
    mean: float | None
    std: float | None
    minimum: float | None
    maximum: float | None
    median: float | None
    p95: float | None
    window_start: datetime | None
    window_end: datetime | None


def compute_rolling_baseline(
    *,
    service_name: str,
    metric_name: str,
    history_values: list[float],
    window_minutes: int = 15,
    min_samples: int = 8,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    clip_outliers_iqr: bool = True,
    version: str = "baseline-v1.0",
) -> BaselineStats:
    """Compute statistical baseline strictly on prior historical observations (excludes current value).

    When clip_outliers_iqr=True, extreme points outside [Q1 - 3*IQR, Q3 + 3*IQR] are excluded
    from the baseline mean/std to prevent transient anomalies from contaminating normal behavior.
    """
    n_raw = len(history_values)
    if n_raw < min_samples:
        return BaselineStats(
            service_name=service_name,
            metric_name=metric_name,
            window_minutes=window_minutes,
            version=version,
            status=QualityStatus.INSUFFICIENT_DATA,
            count=n_raw,
            mean=None,
            std=None,
            minimum=None,
            maximum=None,
            median=None,
            p95=None,
            window_start=window_start,
            window_end=window_end,
        )

    arr = np.asarray(history_values, dtype=np.float64)
    if clip_outliers_iqr and arr.size >= 8:
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = q3 - q1
        if iqr > 0:
            lower = q1 - 3.0 * iqr
            upper = q3 + 3.0 * iqr
            filtered = arr[(arr >= lower) & (arr <= upper)]
            if filtered.size >= min_samples:
                arr = filtered

    return BaselineStats(
        service_name=service_name,
        metric_name=metric_name,
        window_minutes=window_minutes,
        version=version,
        status=QualityStatus.VALID,
        count=int(arr.size),
        mean=float(np.mean(arr)),
        std=float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
        minimum=float(np.min(arr)),
        maximum=float(np.max(arr)),
        median=float(np.median(arr)),
        p95=float(np.percentile(arr, 95)),
        window_start=window_start,
        window_end=window_end,
    )
