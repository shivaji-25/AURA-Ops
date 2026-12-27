from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from ..normalization import NormalizedSignal, normalize_metric_sample
from .http_base import AdapterQueryError, HttpTelemetryClient

ALLOWED_PROMETHEUS_SERVICES = frozenset(
    {
        "api-gateway",
        "auth-service",
        "catalog-service",
        "booking-service",
        "payment-service",
        "notification-service",
        "admin-service",
    }
)


@dataclass(frozen=True)
class MetricTemplate:
    key: str
    promql_template: str
    unit: str
    description: str


@dataclass(frozen=True)
class PrometheusTargetSnapshot:
    service: str
    health: str  # UP | DOWN | UNKNOWN
    last_scrape_at: datetime | None
    last_scrape_duration_ms: float | None
    scrape_interval_sec: float | None
    last_error: str | None
    scrape_url: str | None


def _parse_rfc3339(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    if value.startswith("0001-01-01"):
        return None
    try:
        cleaned = value.replace("Z", "+00:00")
        # Truncate fractional seconds beyond 6 digits (Python 3.14 handles up to 6 cleanly across formats)
        if "." in cleaned:
            head, rest = cleaned.split(".", 1)
            tz_idx = max(rest.find("+"), rest.find("-"))
            if tz_idx != -1:
                frac, tz = rest[:tz_idx], rest[tz_idx:]
                cleaned = f"{head}.{frac[:6]}{tz}"
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _parse_duration_sec(value: Any) -> float | None:
    if not value or not isinstance(value, str):
        return None
    s = value.strip().lower()
    try:
        if s.endswith("ms"):
            return float(s[:-2]) / 1000.0
        if s.endswith("s"):
            return float(s[:-1])
        if s.endswith("m"):
            return float(s[:-1]) * 60.0
        return float(s)
    except ValueError:
        return None


# Verified Phase 3 metric names — NO arbitrary raw PromQL accepted from API clients.
METRIC_TEMPLATES: dict[str, MetricTemplate] = {
    "service_up": MetricTemplate(
        key="service_up",
        promql_template='up{{job="mycinebook-services", service="{service}"}}',
        unit="state",
        description="Prometheus scrape availability (1=UP, 0=DOWN)",
    ),
    "http_requests_total": MetricTemplate(
        key="http_requests_total",
        promql_template='sum(http_server_requests_seconds_count{{job="mycinebook-services", service="{service}", uri!~"/actuator.*"}})',
        unit="count",
        description="Cumulative non-Actuator HTTP server request count",
    ),
    "http_request_rate": MetricTemplate(
        key="http_request_rate",
        promql_template='sum(rate(http_server_requests_seconds_count{{job="mycinebook-services", service="{service}", uri!~"/actuator.*"}}[1m]))',
        unit="req/s",
        description="1m non-Actuator request throughput",
    ),
    "http_error_rate": MetricTemplate(
        key="http_error_rate",
        promql_template='sum(rate(http_server_requests_seconds_count{{job="mycinebook-services", service="{service}", uri!~"/actuator.*", outcome=~"CLIENT_ERROR|SERVER_ERROR"}}[1m]))',
        unit="req/s",
        description="1m non-Actuator HTTP 4xx/5xx error rate",
    ),
    "http_server_error_rate": MetricTemplate(
        key="http_server_error_rate",
        promql_template='sum(rate(http_server_requests_seconds_count{{job="mycinebook-services", service="{service}", uri!~"/actuator.*", outcome="SERVER_ERROR"}}[1m]))',
        unit="req/s",
        description="1m non-Actuator HTTP 5xx server error rate (excludes expected 4xx client errors)",
    ),
    "http_latency_p95": MetricTemplate(
        key="http_latency_p95",
        promql_template='histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{{job="mycinebook-services", service="{service}", uri!~"/actuator.*"}}[1m])))',
        unit="s",
        description="1m non-Actuator p95 HTTP response latency",
    ),
    "jvm_heap_used_bytes": MetricTemplate(
        key="jvm_heap_used_bytes",
        promql_template='sum(jvm_memory_used_bytes{{job="mycinebook-services", service="{service}", area="heap"}})',
        unit="bytes",
        description="JVM heap memory used",
    ),
    "process_cpu_usage": MetricTemplate(
        key="process_cpu_usage",
        promql_template='process_cpu_usage{{job="mycinebook-services", service="{service}"}}',
        unit="ratio",
        description="JVM process CPU usage (0.0-1.0)",
    ),
    "jvm_threads_live": MetricTemplate(
        key="jvm_threads_live",
        promql_template='jvm_threads_live_threads{{job="mycinebook-services", service="{service}"}}',
        unit="threads",
        description="Live JVM threads",
    ),
    "hikaricp_connections_active": MetricTemplate(
        key="hikaricp_connections_active",
        promql_template='hikaricp_connections_active{{job="mycinebook-services", service="{service}"}}',
        unit="connections",
        description="Active HikariCP DB connections",
    ),
    "hikaricp_connections_max": MetricTemplate(
        key="hikaricp_connections_max",
        promql_template='hikaricp_connections_max{{job="mycinebook-services", service="{service}"}}',
        unit="connections",
        description="Maximum HikariCP DB pool size",
    ),
}

GROUPED_METRIC_TEMPLATES: dict[str, str] = {
    "process_cpu_usage": 'process_cpu_usage{job="mycinebook-services"}',
    "jvm_heap_used_bytes": 'sum by (service) (jvm_memory_used_bytes{job="mycinebook-services", area="heap"})',
    "jvm_heap_max_bytes": 'sum by (service) (jvm_memory_max_bytes{job="mycinebook-services", area="heap"})',
    "http_request_rate": 'sum by (service) (rate(http_server_requests_seconds_count{job="mycinebook-services", uri!~"/actuator.*"}[1m]))',
    "http_error_rate": 'sum by (service) (rate(http_server_requests_seconds_count{job="mycinebook-services", uri!~"/actuator.*", outcome=~"CLIENT_ERROR|SERVER_ERROR"}[1m]))',
    "http_server_error_rate": 'sum by (service) (rate(http_server_requests_seconds_count{job="mycinebook-services", uri!~"/actuator.*", outcome="SERVER_ERROR"}[1m]))',
    "http_latency_p95": 'histogram_quantile(0.95, sum by (service, le) (rate(http_server_requests_seconds_bucket{job="mycinebook-services", uri!~"/actuator.*"}[1m])))',
    "hikaricp_connections_active": 'hikaricp_connections_active{job="mycinebook-services"}',
    "hikaricp_connections_max": 'hikaricp_connections_max{job="mycinebook-services"}',
}


class PrometheusAdapter:
    """Read-only Prometheus adapter restricted to allowlisted metric templates."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_sec: float = 5.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = HttpTelemetryClient(
            base_url, timeout_sec=timeout_sec, max_retries=max_retries, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def health_check(self) -> bool:
        return self._client.check_get_ok("/-/ready")

    def _validate_request(self, service: str, metric_key: str) -> MetricTemplate:
        if service not in ALLOWED_PROMETHEUS_SERVICES:
            raise AdapterQueryError(f"Service '{service}' is not an allowed Prometheus target.")
        template = METRIC_TEMPLATES.get(metric_key)
        if template is None:
            raise AdapterQueryError(f"Metric template '{metric_key}' is not allowlisted.")
        return template

    def query_instant(self, service: str, metric_key: str) -> NormalizedSignal:
        template = self._validate_request(service, metric_key)
        promql = template.promql_template.format(service=service)
        payload = self._client.get_json("/api/v1/query", params={"query": promql})
        if payload.get("status") != "success":
            raise AdapterQueryError(f"Prometheus query failed: {payload.get('errorType', 'unknown')}")

        results = payload.get("data", {}).get("result", [])
        if not results:
            return normalize_metric_sample(
                service_name=service,
                metric_name=metric_key,
                unit=template.unit,
                raw_value=None,
                observed_at=datetime.now(timezone.utc),
                external_ref=f"prometheus://query?template={metric_key}&service={service}",
                source_available=True,
            )

        sample = results[0].get("value", [])
        ts = sample[0] if len(sample) >= 2 else None
        raw_val = sample[1] if len(sample) >= 2 else None
        return normalize_metric_sample(
            service_name=service,
            metric_name=metric_key,
            unit=template.unit,
            raw_value=raw_val,
            observed_at=ts,
            external_ref=f"prometheus://query?template={metric_key}&service={service}",
            source_available=True,
        )

    def query_instant_all_services(self, metric_key: str) -> dict[str, float | None]:
        """Execute a single grouped PromQL query returning {service: float | None}."""
        promql = GROUPED_METRIC_TEMPLATES.get(metric_key)
        if promql is None:
            raise AdapterQueryError(f"Metric template '{metric_key}' is not allowlisted for grouped query.")
        payload = self._client.get_json("/api/v1/query", params={"query": promql})
        if payload.get("status") != "success":
            raise AdapterQueryError(f"Prometheus query failed: {payload.get('errorType', 'unknown')}")
        out: dict[str, float | None] = {}
        for item in payload.get("data", {}).get("result", []):
            svc = item.get("metric", {}).get("service")
            if svc not in ALLOWED_PROMETHEUS_SERVICES:
                continue
            val_pair = item.get("value", [])
            raw = val_pair[1] if len(val_pair) >= 2 else None
            try:
                num = float(raw) if raw is not None else None
                if num is not None and (num != num or num in (float("inf"), float("-inf"))):
                    num = None
            except (TypeError, ValueError):
                num = None
            out[svc] = num
        return out

    def query_range(
        self,
        service: str,
        metric_key: str,
        *,
        start_utc: datetime,
        end_utc: datetime,
        step_sec: int = 15,
    ) -> list[NormalizedSignal]:
        template = self._validate_request(service, metric_key)
        if end_utc <= start_utc:
            raise AdapterQueryError("end_utc must be after start_utc.")
        promql = template.promql_template.format(service=service)
        payload = self._client.get_json(
            "/api/v1/query_range",
            params={
                "query": promql,
                "start": start_utc.timestamp(),
                "end": end_utc.timestamp(),
                "step": f"{max(5, min(step_sec, 300))}s",
            },
        )
        if payload.get("status") != "success":
            raise AdapterQueryError(f"Prometheus range query failed: {payload.get('errorType', 'unknown')}")

        results = payload.get("data", {}).get("result", [])
        if not results:
            return [
                normalize_metric_sample(
                    service_name=service,
                    metric_name=metric_key,
                    unit=template.unit,
                    raw_value=None,
                    observed_at=end_utc,
                    external_ref=f"prometheus://query_range?template={metric_key}&service={service}",
                )
            ]

        signals: list[NormalizedSignal] = []
        for ts, raw_val in results[0].get("values", []):
            signals.append(
                normalize_metric_sample(
                    service_name=service,
                    metric_name=metric_key,
                    unit=template.unit,
                    raw_value=raw_val,
                    observed_at=ts,
                    external_ref=f"prometheus://query_range?template={metric_key}&service={service}",
                )
            )
        return signals

    def get_targets_health(self) -> dict[str, str]:
        """Return map of {service_name: 'UP'|'DOWN'|'UNKNOWN'} from Prometheus active targets."""
        payload = self._client.get_json("/api/v1/targets")
        active = payload.get("data", {}).get("activeTargets", [])
        statuses: dict[str, str] = {}
        for target in active:
            svc = target.get("labels", {}).get("service")
            if svc in ALLOWED_PROMETHEUS_SERVICES:
                health = str(target.get("health", "unknown")).lower()
                statuses[svc] = "UP" if health == "up" else ("DOWN" if health == "down" else "UNKNOWN")
        return statuses

    def get_targets_details(self) -> dict[str, PrometheusTargetSnapshot]:
        """Return detailed target snapshots including lastScrape timestamps for deduplicated health checks."""
        payload = self._client.get_json("/api/v1/targets")
        active = payload.get("data", {}).get("activeTargets", [])
        snapshots: dict[str, PrometheusTargetSnapshot] = {}
        for target in active:
            svc = target.get("labels", {}).get("service")
            if svc not in ALLOWED_PROMETHEUS_SERVICES:
                continue
            raw_health = str(target.get("health", "unknown")).lower()
            health = "UP" if raw_health == "up" else ("DOWN" if raw_health == "down" else "UNKNOWN")
            dur = target.get("lastScrapeDuration")
            dur_ms = round(float(dur) * 1000.0, 2) if isinstance(dur, (int, float)) else None
            raw_err = str(target.get("lastError") or "").strip()
            snapshots[svc] = PrometheusTargetSnapshot(
                service=svc,
                health=health,
                last_scrape_at=_parse_rfc3339(target.get("lastScrape")),
                last_scrape_duration_ms=dur_ms,
                scrape_interval_sec=_parse_duration_sec(target.get("scrapeInterval")),
                last_error=raw_err[:240] if raw_err else None,
                scrape_url=target.get("scrapeUrl"),
            )
        return snapshots
