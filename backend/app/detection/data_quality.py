from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

from .base import QualityStatus


@dataclass(frozen=True)
class TimePoint:
    observed_at: datetime
    value: float | None
    quality: QualityStatus = QualityStatus.VALID


@dataclass(frozen=True)
class ValidationReport:
    status: QualityStatus
    valid_points: list[TimePoint]
    dropped_invalid: int
    dropped_duplicates: int
    dropped_stale: int
    counter_resets: int


def validate_scalar(
    value: float | int | str | None,
    *,
    observed_at: datetime | None = None,
    now_utc: datetime | None = None,
    max_staleness_sec: float = 180.0,
) -> tuple[float | None, QualityStatus]:
    """Validate a single numeric observation; never convert missing/NaN/Inf into 0."""
    if value is None or value == "":
        return None, QualityStatus.MISSING
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None, QualityStatus.INVALID
    if math.isnan(num) or math.isinf(num):
        return None, QualityStatus.INVALID

    if observed_at is not None:
        now = now_utc or datetime.now(timezone.utc)
        obs = observed_at if observed_at.tzinfo else observed_at.replace(tzinfo=timezone.utc)
        if (now - obs).total_seconds() > max_staleness_sec:
            return num, QualityStatus.STALE

    return num, QualityStatus.VALID


def validate_series(
    points: list[tuple[datetime, float | int | str | None]],
    *,
    min_samples: int = 1,
    is_counter: bool = False,
    now_utc: datetime | None = None,
    max_staleness_sec: float | None = None,
) -> ValidationReport:
    """Clean a chronological series: deduplicate timestamps, drop NaN/Inf/stale, track counter resets."""
    by_ts: dict[datetime, float | int | str | None] = {}
    dropped_dups = 0
    for ts, raw in points:
        aware_ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        if aware_ts in by_ts:
            dropped_dups += 1
        by_ts[aware_ts] = raw

    valid_points: list[TimePoint] = []
    dropped_invalid = 0
    dropped_stale = 0
    counter_resets = 0
    prev_val: float | None = None

    for ts in sorted(by_ts.keys()):
        raw = by_ts[ts]
        val, status = validate_scalar(
            raw,
            observed_at=ts if max_staleness_sec is not None else None,
            now_utc=now_utc,
            max_staleness_sec=max_staleness_sec or 1e12,
        )
        if status == QualityStatus.STALE:
            dropped_stale += 1
            continue
        if status != QualityStatus.VALID or val is None:
            dropped_invalid += 1
            continue
        if is_counter and prev_val is not None and val < prev_val:
            counter_resets += 1
            prev_val = val
            continue
        prev_val = val
        valid_points.append(TimePoint(observed_at=ts, value=val, quality=QualityStatus.VALID))

    if not valid_points:
        final_status = QualityStatus.STALE if dropped_stale > 0 else QualityStatus.MISSING
    elif len(valid_points) < min_samples:
        final_status = QualityStatus.INSUFFICIENT_DATA
    else:
        final_status = QualityStatus.VALID

    return ValidationReport(
        status=final_status,
        valid_points=valid_points,
        dropped_invalid=dropped_invalid,
        dropped_duplicates=dropped_dups,
        dropped_stale=dropped_stale,
        counter_resets=counter_resets,
    )
