from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any

import httpx

from ..adapters import (
    AdapterQueryError,
    AdapterUnavailableError,
    LokiAdapter,
    PrometheusAdapter,
    TempoAdapter,
)
from ..core.errors import AuraAppError
from ..normalization import normalize_metric_sample
from ..schemas.telemetry import (
    LogsQueryResponse,
    MetricsQueryResponse,
    SpanDto,
    TelemetryStatusResponse,
    TraceDetailDto,
    TracesQueryResponse,
)


_OVERVIEW_CACHE_TTL_SEC = 10.0
_overview_cache_lock = threading.Lock()
_overview_cache: dict[tuple[str, str, int], tuple[float, dict[str, Any]]] = {}


class TelemetryService:
    """Facade orchestrating independent Prometheus, Loki, and Tempo adapters."""

    def __init__(
        self,
        *,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
        grafana_url: str = "http://127.0.0.1:3000",
    ) -> None:
        self.prometheus = prometheus
        self.loki = loki
        self.tempo = tempo
        self.grafana_url = grafana_url.rstrip("/")

    def _check_grafana(self) -> bool:
        if not self.grafana_url:
            return False
        try:
            r = httpx.get(f"{self.grafana_url}/api/health", timeout=1.5)
            return r.status_code == 200
        except Exception:
            return False

    def get_status(self) -> TelemetryStatusResponse:
        return TelemetryStatusResponse(
            prometheus="UP" if self.prometheus.health_check() else "DOWN",
            loki="UP" if self.loki.health_check() else "DOWN",
            tempo="UP" if self.tempo.health_check() else "DOWN",
            checked_at=datetime.now(timezone.utc),
        )

    def get_overview(
        self,
        *,
        service: str = "api-gateway",
        window_minutes: int = 15,
        service_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Aggregated System Overview telemetry (grouped PromQL + 10s TTL cache)."""
        cache_key = (getattr(self.prometheus._client, "base_url", ""), service, window_minutes)
        now_mono = time.monotonic()
        if service_names is None:
            with _overview_cache_lock:
                cached = _overview_cache.get(cache_key)
                if cached and (now_mono - cached[0]) < _OVERVIEW_CACHE_TTL_SEC:
                    return cached[1]

        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=max(5, min(window_minutes, 1440)))
        step_sec = 60 if window_minutes <= 60 else 300
        svcs = service_names or [
            "api-gateway", "auth-service", "catalog-service", "booking-service",
            "payment-service", "admin-service", "notification-service",
        ]

        prom_up = self.prometheus.health_check()
        loki_up = self.loki.health_check()
        tempo_up = self.tempo.health_check()
        grafana_up = self._check_grafana()

        def _range(svc: str, key: str) -> list[dict[str, Any]]:
            if not prom_up:
                return []
            try:
                sigs = self.prometheus.query_range(svc, key, start_utc=start, end_utc=end, step_sec=step_sec)
                out = []
                for s in sigs:
                    if s.metric_value is None:
                        continue
                    out.append({"ts": s.observed_at.strftime("%H:%M"), "val": float(s.metric_value)})
                return out
            except Exception:
                return []

        def _grouped(key: str) -> dict[str, float | None]:
            if not prom_up:
                return {}
            try:
                return self.prometheus.query_instant_all_services(key)
            except Exception:
                return {}

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_cpu = pool.submit(_range, service, "process_cpu_usage")
            f_heap = pool.submit(_range, service, "jvm_heap_used_bytes")
            f_req = pool.submit(_range, service, "http_request_rate")
            f_err = pool.submit(_range, service, "http_error_rate")
            f_p95 = pool.submit(_range, service, "http_latency_p95")
            f_db_act = pool.submit(_range, "booking-service" if service == "api-gateway" else service, "hikaricp_connections_active")
            f_db_max = pool.submit(_range, "booking-service" if service == "api-gateway" else service, "hikaricp_connections_max")

            f_g_cpu = pool.submit(_grouped, "process_cpu_usage")
            f_g_heap = pool.submit(_grouped, "jvm_heap_used_bytes")
            f_g_req = pool.submit(_grouped, "http_request_rate")
            f_g_p95 = pool.submit(_grouped, "http_latency_p95")

            cpu_pts = [{"ts": p["ts"], "value": round(p["val"] * 100.0, 3)} for p in f_cpu.result()]
            heap_pts = [{"ts": p["ts"], "value": round(p["val"] / (1024 * 1024), 2)} for p in f_heap.result()]
            req_raw = f_req.result()
            err_raw = f_err.result()
            req_pts = [{"ts": p["ts"], "value": round(p["val"], 4)} for p in req_raw]
            err_by_ts = {p["ts"]: p["val"] for p in err_raw}
            err_ratio_pts = [
                {
                    "ts": p["ts"],
                    "value": round((err_by_ts.get(p["ts"], 0.0) / p["val"]) * 100.0, 2) if p["val"] > 0 else 0.0,
                }
                for p in req_raw
            ]
            p95_pts = [{"ts": p["ts"], "value": round(p["val"] * 1000.0, 2)} for p in f_p95.result()]
            db_max_map = {p["ts"]: p["val"] for p in f_db_max.result()}
            db_pool_pts = [
                {
                    "ts": p["ts"],
                    "active": round(p["val"], 2),
                    "utilization_pct": round((p["val"] / db_max_map[p["ts"]]) * 100.0, 2)
                    if db_max_map.get(p["ts"], 0) > 0
                    else None,
                }
                for p in f_db_act.result()
            ]

            g_cpu, g_heap, g_req, g_p95 = f_g_cpu.result(), f_g_heap.result(), f_g_req.result(), f_g_p95.result()
            matrix: dict[str, dict[str, float | None]] = {}
            for s in svcs:
                cv, mv, rv, lv = g_cpu.get(s), g_heap.get(s), g_req.get(s), g_p95.get(s)
                matrix[s] = {
                    "cpu_pct": round(cv * 100.0, 2) if cv is not None else None,
                    "heap_mb": round(mv / (1024 * 1024), 1) if mv is not None else None,
                    "req_rate": round(rv, 3) if rv is not None else None,
                    "p95_ms": round(lv * 1000.0, 2) if lv is not None else None,
                }

        recent_errors: list[dict[str, Any]] = []
        if loki_up:
            try:
                logs = self.loki.query_logs(severity="ERROR", start_utc=start, end_utc=end, limit=5)
                recent_errors = [
                    {
                        "service": lg.service_name,
                        "observed_at": lg.observed_at.isoformat(),
                        "severity": lg.severity,
                        "trace_id": lg.trace_id,
                        "message": lg.message_redacted,
                    }
                    for lg in logs
                ]
            except Exception:
                recent_errors = []

        payload = {
            "service": service,
            "db_pool_service": "booking-service" if service == "api-gateway" else service,
            "window_minutes": window_minutes,
            "checked_at": end.isoformat(),
            "source_available": {"prometheus": prom_up, "loki": loki_up, "tempo": tempo_up, "grafana": grafana_up},
            "series": {
                "cpu_pct": cpu_pts,
                "jvm_heap_mb": heap_pts,
                "http_request_rate": req_pts,
                "http_latency_p95_ms": p95_pts,
                "http_error_ratio_pct": err_ratio_pts,
                "db_pool": db_pool_pts,
            },
            "service_matrix": matrix,
            "recent_errors": recent_errors,
            "grafana_url": "http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability",
        }
        if service_names is None:
            with _overview_cache_lock:
                _overview_cache[cache_key] = (time.monotonic(), payload)
        return payload

    def query_metrics(
        self,
        *,
        service: str,
        metric_key: str,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        step_sec: int = 15,
    ) -> MetricsQueryResponse:
        try:
            if start_utc is not None and end_utc is not None:
                signals = self.prometheus.query_range(
                    service, metric_key, start_utc=start_utc, end_utc=end_utc, step_sec=step_sec
                )
            else:
                signals = [self.prometheus.query_instant(service, metric_key)]
            return MetricsQueryResponse(
                service=service,
                metric_key=metric_key,
                source_available=True,
                signals=signals,
            )
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            unavailable = normalize_metric_sample(
                service_name=service,
                metric_name=metric_key,
                unit="unknown",
                raw_value=None,
                observed_at=datetime.now(timezone.utc),
                external_ref=f"prometheus://query?template={metric_key}&service={service}",
                source_available=False,
            )
            return MetricsQueryResponse(
                service=service,
                metric_key=metric_key,
                source_available=False,
                signals=[unavailable],
            )

    def query_logs(
        self,
        *,
        service: str | None = None,
        severity: str | None = None,
        trace_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        limit: int = 50,
    ) -> LogsQueryResponse:
        end = end_utc or datetime.now(timezone.utc)
        start = start_utc or (end - timedelta(minutes=30))
        try:
            signals = self.loki.query_logs(
                service=service,
                severity=severity,
                trace_id=trace_id,
                start_utc=start,
                end_utc=end,
                limit=limit,
            )
            return LogsQueryResponse(
                service=service,
                severity=severity,
                trace_id=trace_id,
                source_available=True,
                signals=signals,
            )
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            return LogsQueryResponse(
                service=service,
                severity=severity,
                trace_id=trace_id,
                source_available=False,
                signals=[],
            )

    def query_traces(
        self,
        *,
        service: str | None = None,
        trace_id: str | None = None,
        limit: int = 10,
    ) -> TracesQueryResponse:
        try:
            if trace_id is not None:
                parsed = self.tempo.get_trace(trace_id)
                detail = TraceDetailDto(
                    trace_id=parsed.trace_id,
                    root_service=parsed.root_service,
                    root_operation=parsed.root_operation,
                    duration_ms=parsed.duration_ms,
                    participating_services=parsed.participating_services,
                    span_count=len(parsed.spans),
                    error_span_count=parsed.error_span_count,
                    spans=[
                        SpanDto(
                            span_id=s.span_id,
                            parent_span_id=s.parent_span_id,
                            service_name=s.service_name,
                            operation_name=s.operation_name,
                            duration_ms=s.duration_ms,
                            is_error=s.is_error,
                        )
                        for s in parsed.spans
                    ],
                    signal=parsed.signal,
                )
                return TracesQueryResponse(source_available=True, trace_detail=detail)
            summaries = self.tempo.search_traces(service=service, limit=limit)
            return TracesQueryResponse(source_available=True, traces=summaries)
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            return TracesQueryResponse(source_available=False, traces=[])
