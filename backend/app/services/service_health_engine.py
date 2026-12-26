from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class HealthThresholds:
    degraded_error_ratio_pct: float = 5.0
    degraded_p95_ms: float = 1500.0
    degraded_heap_pct: float = 90.0
    degraded_db_pool_pct: float = 85.0
    stale_after_sec: float = 300.0


@dataclass(frozen=True)
class EvaluatedServiceHealth:
    service_id: int
    name: str
    status: str  # UP | DOWN | DEGRADED | UNKNOWN
    freshness: str  # FRESH | STALE | MISSING | UNAVAILABLE
    explanation: str
    available_evidence: list[str]
    missing_evidence: list[str]


def evaluate_service_health(
    *,
    service_id: int,
    name: str,
    has_prometheus_exporter: bool,
    prometheus_available: bool,
    target_status: str | None,
    last_seen_at: datetime | None,
    error_ratio_pct: float | None = None,
    p95_ms: float | None = None,
    heap_pct: float | None = None,
    db_pool_pct: float | None = None,
    active_incidents: int = 0,
    thresholds: HealthThresholds | None = None,
) -> EvaluatedServiceHealth:
    """Evaluate service health honestly without inventing metrics or marking missing exporters DOWN."""
    cfg = thresholds or HealthThresholds()
    available: list[str] = []
    missing: list[str] = []

    if not has_prometheus_exporter:
        return EvaluatedServiceHealth(
            service_id=service_id,
            name=name,
            status="UNKNOWN",
            freshness="MISSING",
            explanation="No Prometheus exporter configured for this component; status cannot be inferred.",
            available_evidence=[],
            missing_evidence=["prometheus_exporter"],
        )

    if not prometheus_available:
        return EvaluatedServiceHealth(
            service_id=service_id,
            name=name,
            status="UNKNOWN",
            freshness="UNAVAILABLE",
            explanation="Prometheus backend is unreachable; scrape failure alone does not prove application failure.",
            available_evidence=[],
            missing_evidence=["prometheus_backend"],
        )

    available.append("prometheus_target")
    freshness = "FRESH"
    if last_seen_at is not None:
        ts = last_seen_at if last_seen_at.tzinfo else last_seen_at.replace(tzinfo=timezone.utc)
        age_sec = (datetime.now(timezone.utc) - ts).total_seconds()
        if age_sec > cfg.stale_after_sec:
            freshness = "STALE"

    if target_status == "DOWN":
        return EvaluatedServiceHealth(
            service_id=service_id,
            name=name,
            status="DOWN",
            freshness=freshness,
            explanation="Prometheus scrape target reports DOWN (unhealthy/unreachable).",
            available_evidence=available,
            missing_evidence=missing,
        )

    if target_status != "UP":
        missing.append("scrape_sample")
        return EvaluatedServiceHealth(
            service_id=service_id,
            name=name,
            status="UNKNOWN",
            freshness="MISSING",
            explanation="Target not yet scraped or missing UP sample.",
            available_evidence=available,
            missing_evidence=missing,
        )

    degraded_reasons: list[str] = []
    if error_ratio_pct is not None:
        available.append("http_error_ratio")
        if error_ratio_pct >= cfg.degraded_error_ratio_pct:
            degraded_reasons.append(f"HTTP error ratio {error_ratio_pct:.1f}% >= {cfg.degraded_error_ratio_pct}%")
    else:
        missing.append("http_error_ratio")

    if p95_ms is not None:
        available.append("http_latency_p95")
        if p95_ms >= cfg.degraded_p95_ms:
            degraded_reasons.append(f"P95 latency {p95_ms:.1f} ms >= {cfg.degraded_p95_ms} ms")
    else:
        missing.append("http_latency_p95")

    if heap_pct is not None:
        available.append("jvm_heap_pct")
        if heap_pct >= cfg.degraded_heap_pct:
            degraded_reasons.append(f"JVM heap {heap_pct:.1f}% >= {cfg.degraded_heap_pct}%")

    if db_pool_pct is not None:
        available.append("hikaricp_pool_pct")
        if db_pool_pct >= cfg.degraded_db_pool_pct:
            degraded_reasons.append(f"DB pool {db_pool_pct:.1f}% >= {cfg.degraded_db_pool_pct}%")

    if degraded_reasons:
        return EvaluatedServiceHealth(
            service_id=service_id,
            name=name,
            status="DEGRADED",
            freshness=freshness,
            explanation="; ".join(degraded_reasons),
            available_evidence=available,
            missing_evidence=missing,
        )

    note = f"Scrape target UP ({freshness.lower()}); operational thresholds normal."
    if active_incidents > 0:
        note += f" Note: {active_incidents} open incident(s) recorded."
    return EvaluatedServiceHealth(
        service_id=service_id,
        name=name,
        status="UP",
        freshness=freshness,
        explanation=note,
        available_evidence=available,
        missing_evidence=missing,
    )
