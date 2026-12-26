from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class CorrelationWindow:
    """UTC observation windows preventing future-data leakage in online RCA."""

    pre_start: datetime
    incident_start: datetime
    incident_end: datetime
    post_end: datetime
    mode: str  # "ONLINE" | "RETROSPECTIVE"
    analysis_cutoff: datetime

    def contains_online(self, event_ts: datetime) -> bool:
        ts = event_ts if event_ts.tzinfo else event_ts.replace(tzinfo=timezone.utc)
        return self.pre_start <= ts <= self.analysis_cutoff

    def contains_incident(self, event_ts: datetime) -> bool:
        ts = event_ts if event_ts.tzinfo else event_ts.replace(tzinfo=timezone.utc)
        end = min(self.incident_end, self.analysis_cutoff) if self.mode == "ONLINE" else self.incident_end
        return self.incident_start <= ts <= end


def build_correlation_window(
    anchor_utc: datetime,
    *,
    pre_minutes: int = 15,
    incident_minutes: int = 10,
    post_minutes: int = 5,
    mode: str = "ONLINE",
    now_utc: datetime | None = None,
) -> CorrelationWindow:
    anchor = anchor_utc if anchor_utc.tzinfo else anchor_utc.replace(tzinfo=timezone.utc)
    now = now_utc or datetime.now(timezone.utc)
    pre_start = anchor - timedelta(minutes=pre_minutes)
    inc_end = anchor + timedelta(minutes=incident_minutes)
    post_end = inc_end + timedelta(minutes=post_minutes)

    if mode.upper() == "ONLINE":
        cutoff = min(post_end, now)
        norm_mode = "ONLINE"
    else:
        cutoff = post_end
        norm_mode = "RETROSPECTIVE"

    return CorrelationWindow(
        pre_start=pre_start,
        incident_start=anchor,
        incident_end=inc_end,
        post_end=post_end,
        mode=norm_mode,
        analysis_cutoff=cutoff,
    )
