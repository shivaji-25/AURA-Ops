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
_LOKI_ERRORS_CACHE_TTL_SEC = 30.0
_overview_cache_lock = threading.Lock()
_overview_cache: dict[tuple[str, str, int], tuple[float, dict[str, Any]]] = {}
_loki_errors_cache: dict[tuple[str, int], tuple[float, str, list[dict[str, Any]]]] = {}
_grafana_http_pool: httpx.Client | None = None
_grafana_pool_lock = threading.Lock()


def _get_grafana_client() -> httpx.Client:
    global _grafana_http_pool
    with _grafana_pool_lock:
        if _grafana_http_pool is None or _grafana_http_pool.is_closed:
            _grafana_http_pool = httpx.Client(
                timeout=1.5,
                limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
                trust_env=False,
            )
        return _grafana_http_pool


def _step_for_window(window_minutes: int) -> int:
    if window_minutes <= 5:
        return 15
    if window_minutes <= 30:
        return 30
    if window_minutes <= 60:
        return 60
    if window_minutes <= 360:
        return 300
    return 900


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
            r = _get_grafana_client().get(f"{self.grafana_url}/api/health")
            return r.status_code == 200
        except Exception:
            return False

    def get_status(self) -> TelemetryStatusResponse:
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_prom = pool.submit(self.prometheus.health_check)
            f_loki = pool.submit(self.loki.health_check)
            f_tempo = pool.submit(self.tempo.health_check)
            prom_ok = f_prom.result()
            loki_ok = f_loki.result()
            tempo_ok = f_tempo.result()
        return TelemetryStatusResponse(
            prometheus="UP" if prom_ok else "DOWN",
            loki="UP" if loki_ok else "DOWN",
            tempo="UP" if tempo_ok else "DOWN",
            checked_at=datetime.now(timezone.utc),
        )

    def get_overview(
        self,
        *,
        service: str = "api-gateway",
        window_minutes: int = 15,
        service_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Aggregated System Overview telemetry (parallel probes + grouped PromQL + 10s/30s caches)."""
        query_service = "api-gateway" if service in ("ALL", "", None) else service
        cache_key = (getattr(self.prometheus._client, "base_url", ""), query_service, window_minutes)
        now_mono = time.monotonic()
        if service_names is None:
            with _overview_cache_lock:
                cached = _overview_cache.get(cache_key)
                if cached and (now_mono - cached[0]) < _OVERVIEW_CACHE_TTL_SEC:
                    return cached[1]

        end = datetime.now(timezone.utc)
        win = max(5, min(window_minutes, 1440))
        start = end - timedelta(minutes=win)
        step_sec = _step_for_window(win)
        svcs = service_names or [
            "api-gateway", "auth-service", "catalog-service", "booking-service",
            "payment-service", "admin-service", "notification-service",
        ]

        # Run dependency health probes in parallel (saves ~600-1200ms on cold overview loads)
        with ThreadPoolExecutor(max_workers=4) as probe_pool:
            fp = probe_pool.submit(self.prometheus.health_check)
            fl = probe_pool.submit(self.loki.health_check)
            ft = probe_pool.submit(self.tempo.health_check)
            fg = probe_pool.submit(self._check_grafana)
            prom_up = fp.result()
            loki_up = fl.result()
            tempo_up = ft.result()
            grafana_up = fg.result()

        prom_query_count = 0
        prom_count_lock = threading.Lock()

        def _inc_prom() -> None:
            nonlocal prom_query_count
            with prom_count_lock:
                prom_query_count += 1

        def _range(svc: str, key: str) -> list[dict[str, Any]]:
            if not prom_up:
                return []
            try:
                _inc_prom()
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
                _inc_prom()
                return self.prometheus.query_instant_all_services(key)
            except Exception:
                return {}

        db_pool_svc = "booking-service" if query_service == "api-gateway" else query_service
        with ThreadPoolExecutor(max_workers=6) as pool:
            f_cpu = pool.submit(_range, query_service, "process_cpu_usage")
            f_heap = pool.submit(_range, query_service, "jvm_heap_used_bytes")
            f_req = pool.submit(_range, query_service, "http_request_rate")
            f_err = pool.submit(_range, query_service, "http_error_rate")
            f_p95 = pool.submit(_range, query_service, "http_latency_p95")
            f_db_act = pool.submit(_range, db_pool_svc, "hikaricp_connections_active")
            f_db_max = pool.submit(_range, db_pool_svc, "hikaricp_connections_max")

            f_g_cpu = pool.submit(_grouped, "process_cpu_usage")
            f_g_heap = pool.submit(_grouped, "jvm_heap_used_bytes")
            f_g_hmax = pool.submit(_grouped, "jvm_heap_max_bytes")
            f_g_req = pool.submit(_grouped, "http_request_rate")
            f_g_err = pool.submit(_grouped, "http_error_rate")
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
            db_act_raw = f_db_act.result()
            db_max_map = {p["ts"]: p["val"] for p in f_db_max.result()}
            # If requested db_pool_svc had no samples (e.g. booking-service stopped), leave empty honestly
            db_pool_pts = [
                {
                    "ts": p["ts"],
                    "active": round(p["val"], 2),
                    "max": round(db_max_map[p["ts"]], 2) if p["ts"] in db_max_map else None,
                    "utilization_pct": round((p["val"] / db_max_map[p["ts"]]) * 100.0, 2)
                    if db_max_map.get(p["ts"], 0) > 0
                    else None,
                }
                for p in db_act_raw
            ]

            g_cpu = f_g_cpu.result()
            g_heap = f_g_heap.result()
            g_hmax = f_g_hmax.result()
            g_req = f_g_req.result()
            g_err = f_g_err.result()
            g_p95 = f_g_p95.result()
            matrix: dict[str, dict[str, float | None]] = {}
            for s in svcs:
                cv, mv, mh, rv, ev, lv = g_cpu.get(s), g_heap.get(s), g_hmax.get(s), g_req.get(s), g_err.get(s), g_p95.get(s)
                err_pct = (
                    round((ev / rv) * 100.0, 2)
                    if (ev is not None and rv is not None and rv > 0)
                    else (0.0 if rv == 0.0 else None)
                )
                matrix[s] = {
                    "cpu_pct": round(cv * 100.0, 2) if cv is not None else None,
                    "heap_mb": round(mv / (1024 * 1024), 1) if mv is not None else None,
                    "heap_pct": round((mv / mh) * 100.0, 2) if (mv is not None and mh and mh > 0) else None,
                    "req_rate": round(rv, 3) if rv is not None else None,
                    "p95_ms": round(lv * 1000.0, 2) if lv is not None else None,
                    "error_ratio_pct": err_pct,
                }

        # Cache redacted Loki ERROR logs for 30s so 15s chart refreshes don't hammer Loki
        recent_errors: list[dict[str, Any]] = []
        loki_status = "UNAVAILABLE"
        loki_cache_key = (getattr(self.loki._client, "base_url", ""), win)
        if loki_up:
            cached_logs = None
            with _overview_cache_lock:
                c_entry = _loki_errors_cache.get(loki_cache_key)
                if c_entry and (time.monotonic() - c_entry[0]) < _LOKI_ERRORS_CACHE_TTL_SEC:
                    cached_logs = c_entry
            if cached_logs is not None:
                loki_status, recent_errors = cached_logs[1], cached_logs[2]
            else:
                try:
                    logs = self.loki.query_logs(severity="ERROR", start_utc=start, end_utc=end, limit=5)
                    recent_errors = [
                        {
                            "service": lg.service_name,
                            "observed_at": lg.observed_at.isoformat(),
                            "severity": lg.severity,
                            "trace_id": lg.trace_id,
                            "message": lg.summary_redacted,
                        }
                        for lg in logs
                    ]
                    loki_status = "UP"
                    with _overview_cache_lock:
                        _loki_errors_cache[loki_cache_key] = (time.monotonic(), loki_status, recent_errors)
                except Exception:
                    recent_errors = []
                    loki_status = "QUERY_FAILED"

        grafana_base = f"{self.grafana_url}/d/cinebook-app-obs/cinebook-application-observability"
        grafana_deep = f"{grafana_base}?var-service={query_service}&from=now-{win}m&to=now" if service not in ("ALL", "", None) else f"{grafana_base}?from=now-{win}m&to=now"

        payload = {
            "service": query_service,
            "requested_service": service,
            "db_pool_service": db_pool_svc,
            "window_minutes": win,
            "step_sec": step_sec,
            "checked_at": end.isoformat(),
            "source_available": {"prometheus": prom_up, "loki": loki_up, "tempo": tempo_up, "grafana": grafana_up},
            "loki_status": loki_status,
            "prometheus_query_count": prom_query_count,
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
            "grafana_url": grafana_deep,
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
