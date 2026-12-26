from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .base import BehavioralInvariantDef, BusinessObservation


@dataclass(frozen=True)
class TemporalCheckResult:
    state: str  # "READY" | "PENDING_GRACE" | "STALE" | "DUPLICATE" | "EXPIRED_WINDOW"
    reason: str


class TemporalConsistencyValidator:
    """Enforces grace periods, freshness bounds, and duplicate event suppression."""

    def __init__(self) -> None:
        self._seen_keys: set[str] = set()

    def reset_seen(self) -> None:
        self._seen_keys.clear()

    def validate(
        self,
        invariant: BehavioralInvariantDef,
        obs: BusinessObservation,
        *,
        now_utc: datetime | None = None,
    ) -> TemporalCheckResult:
        now = now_utc or datetime.now(timezone.utc)
        obs_ts = obs.observed_at
        if obs_ts.tzinfo is None:
            obs_ts = obs_ts.replace(tzinfo=timezone.utc)
        age_sec = max(obs.event_age_sec, (now - obs_ts).total_seconds())

        if obs.duplicate_key:
            key = f"{invariant.invariant_code}:{obs.duplicate_key}"
            if key in self._seen_keys:
                return TemporalCheckResult("DUPLICATE", f"Duplicate observation suppressed ({obs.duplicate_key}).")
            self._seen_keys.add(key)

        if obs.is_pending and age_sec < invariant.grace_period_sec:
            return TemporalCheckResult(
                "PENDING_GRACE",
                f"Operation pending within grace period ({age_sec:.1f}s < {invariant.grace_period_sec}s).",
            )

        if age_sec > invariant.max_staleness_sec:
            return TemporalCheckResult(
                "STALE",
                f"Observation age {age_sec:.1f}s exceeds max_staleness_sec={invariant.max_staleness_sec}s.",
            )

        return TemporalCheckResult("READY", f"Observation fresh ({age_sec:.1f}s old).")
