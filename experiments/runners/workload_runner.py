from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from experiments.adapters.detection_adapter import run_detection_on_adapters
from experiments.adapters.invariant_adapter import evaluate_live_inv06
from experiments.adapters.telemetry_adapter import AdapterBundle, build_live_adapters
from experiments.evaluation.latency_evaluator import summarize_latencies_ms

# Verified read-only public endpoints in MyCineBook (zero mutations, zero PII, zero payments/emails)
READ_ONLY_CATALOG_ENDPOINTS: tuple[str, ...] = (
    "/api/catalog/movies/featured",
    "/api/catalog/movies",
    "/api/catalog/theaters",
    "/api/catalog/theaters/map",
)


@dataclass(frozen=True)
class WorkloadBaselineResult:
    target_service: str
    gateway_base_url: str
    started_at_utc: str
    finished_at_utc: str
    duration_sec: float
    warmup_requests: int
    steady_requests: int
    request_rate_rps: float
    error_count: int
    error_ratio: float
    warmup_latency_ms: dict[str, Any]
    steady_latency_ms: dict[str, Any]
    prometheus_snapshot: dict[str, float | None]
    loki_log_count_15m: int | None
    tempo_trace_count: int | None
    detection_summary: dict[str, Any]
    detection_latency_ms: float
    anomaly_count: int
    false_alerts: int
    inv06_status: str
    inv06_http_status: int | None
    evidence_refs: list[str] = field(default_factory=list)
    aborted: bool = False
    abort_reason: str | None = None


def _http_get_timed(url: str, timeout_sec: float = 5.0) -> tuple[int | None, float]:
    t0 = time.perf_counter()
    status: int | None = None
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            _ = resp.read(2048)  # Drain bounded prefix
            status = int(resp.status)
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
    except Exception:
        status = None
    return status, round((time.perf_counter() - t0) * 1000.0, 2)


def run_f01_steady_baseline(
    *,
    gateway_base_url: str = "http://localhost:8080",
    target_service: str = "catalog-service",
    warmup_requests: int = 8,
    steady_requests: int = 24,
    interval_sec: float = 0.25,
    max_duration_sec: float = 30.0,
    adapters: AdapterBundle | None = None,
) -> WorkloadBaselineResult:
    """Execute bounded, reproducible read-only F01 baseline separating warm-up vs steady-state.

    NOTE: Against the shared dev stack this is strictly `LIVE_DEVELOPMENT` (NOT `LIVE_ISOLATED`).
    """
    started_dt = datetime.now(timezone.utc)
    t_wall_start = time.perf_counter()
    aborted = False
    abort_reason: str | None = None

    # 1. Warm-up phase (excluded from steady-state stats)
    warmup_lats: list[float] = []
    for i in range(warmup_requests):
        if (time.perf_counter() - t_wall_start) >= max_duration_sec:
            aborted, abort_reason = True, "MAX_DURATION_REACHED_DURING_WARMUP"
            break
        ep = READ_ONLY_CATALOG_ENDPOINTS[i % len(READ_ONLY_CATALOG_ENDPOINTS)]
        _, lat = _http_get_timed(f"{gateway_base_url.rstrip('/')}{ep}")
        warmup_lats.append(lat)
        if interval_sec > 0:
            time.sleep(min(interval_sec, 0.5))

    # 2. Steady-state measurement phase
    steady_lats: list[float] = []
    err_count = 0
    t_steady_start = time.perf_counter()
    if not aborted:
        for i in range(steady_requests):
            if (time.perf_counter() - t_wall_start) >= max_duration_sec:
                aborted, abort_reason = True, "MAX_DURATION_REACHED_DURING_STEADY"
                break
            ep = READ_ONLY_CATALOG_ENDPOINTS[i % len(READ_ONLY_CATALOG_ENDPOINTS)]
            status, lat = _http_get_timed(f"{gateway_base_url.rstrip('/')}{ep}")
            steady_lats.append(lat)
            if status is None or status >= 400:
                err_count += 1
            if i >= 4 and (err_count / len(steady_lats)) > 0.20:
                aborted, abort_reason = True, "HTTP_ERROR_RATE_EXCEEDED_20_PCT"
                break
            if interval_sec > 0:
                time.sleep(min(interval_sec, 0.5))
    steady_dur = max(0.001, time.perf_counter() - t_steady_start)
    total_dur = round(time.perf_counter() - t_wall_start, 3)

    # 3. Collect real Prometheus, Loki, Tempo observations
    live = adapters or build_live_adapters()
    now = datetime.now(timezone.utc)
    prom_keys = (
        "process_cpu_usage",
        "jvm_heap_used_bytes",
        "jvm_threads_live",
        "hikaricp_connections_active",
        "hikaricp_connections_max",
        "http_request_rate",
        "http_error_rate",
        "http_latency_p95",
    )
    prom_snap: dict[str, float | None] = {}
    refs: list[str] = [f"{gateway_base_url.rstrip('/')}{ep}" for ep in READ_ONLY_CATALOG_ENDPOINTS]
    for key in prom_keys:
        try:
            sig = live.prometheus.query_instant(target_service, key)
            prom_snap[key] = float(sig.metric_value) if sig.is_available and sig.metric_value is not None else None
            if sig.external_ref:
                refs.append(sig.external_ref)
        except Exception:
            prom_snap[key] = None

    loki_cnt: int | None = None
    try:
        logs = live.loki.query_logs(
            service=target_service,
            start_utc=now - timedelta(minutes=15),
            end_utc=now,
            limit=50,
        )
        loki_cnt = len(logs)
        refs.append(f"loki://query_range?service={target_service}&window=15m")
    except Exception:
        loki_cnt = None

    tempo_cnt: int | None = None
    try:
        traces = live.tempo.search_traces(service=target_service, limit=10)
        tempo_cnt = len([t for t in traces if "actuator" not in str(t.get("rootTraceName", "")).lower()])
        refs.append(f"tempo://search?service={target_service}")
    except Exception:
        tempo_cnt = None

    # 4. Run real DetectionEngine against live Prometheus series
    det_out = run_detection_on_adapters(
        prometheus=live.prometheus,
        service_name=target_service,
        now_utc=now,
        window_minutes=15,
        max_staleness_sec=300.0,
        service_criticality="HIGH",
    )
    refs.extend(det_out.evidence_refs)

    # 5. Live INV-06 security isolation check
    inv_out = evaluate_live_inv06(gateway_base_url=gateway_base_url)
    refs.extend(inv_out.evidence_refs)
    inv06_http = inv_out.evaluation_dicts[0].get("observed_summary") if inv_out.evaluation_dicts else None
    gw_code: int | None = None
    if isinstance(inv06_http, str) and "404" in inv06_http:
        gw_code = 404
    elif isinstance(inv06_http, str) and "200" in inv06_http:
        gw_code = 200

    warm_stats = summarize_latencies_ms(warmup_lats)
    steady_stats = summarize_latencies_ms(steady_lats)
    steady_n = len(steady_lats)
    err_ratio = round(err_count / steady_n, 4) if steady_n > 0 else 0.0
    rps = round(steady_n / steady_dur, 3)

    return WorkloadBaselineResult(
        target_service=target_service,
        gateway_base_url=gateway_base_url,
        started_at_utc=started_dt.isoformat(),
        finished_at_utc=datetime.now(timezone.utc).isoformat(),
        duration_sec=total_dur,
        warmup_requests=len(warmup_lats),
        steady_requests=steady_n,
        request_rate_rps=rps,
        error_count=err_count,
        error_ratio=err_ratio,
        warmup_latency_ms=warm_stats.__dict__,
        steady_latency_ms=steady_stats.__dict__,
        prometheus_snapshot=prom_snap,
        loki_log_count_15m=loki_cnt,
        tempo_trace_count=tempo_cnt,
        detection_summary=det_out.detector_summary,
        detection_latency_ms=det_out.latency_ms,
        anomaly_count=len(det_out.anomalies_for_rca),
        false_alerts=len(det_out.anomalies_for_rca),  # Any alert during fault-free F01 control is a false alert
        inv06_status=inv_out.overall_status,
        inv06_http_status=gw_code,
        evidence_refs=sorted(set(refs)),
        aborted=aborted,
        abort_reason=abort_reason,
    )
