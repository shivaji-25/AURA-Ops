from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from experiments.fixtures.telemetry_fixtures import ScenarioTelemetryFixture

_SVC_RE = re.compile(r'service="([^"]+)"')
_RESOURCE_SVC_RE = re.compile(r'resource\.service\.name="([^"]+)"')
_LEVEL_RE = re.compile(r'level="([^"]+)"')


def _match_metric_key(promql: str) -> str | None:
    if promql.startswith("up{"):
        return "service_up"
    if "process_cpu_usage" in promql:
        return "process_cpu_usage"
    if "jvm_memory_used_bytes" in promql:
        return "jvm_heap_used_bytes"
    if "jvm_threads_live_threads" in promql:
        return "jvm_threads_live"
    if "hikaricp_connections_active" in promql:
        return "hikaricp_connections_active"
    if "hikaricp_connections_max" in promql:
        return "hikaricp_connections_max"
    if "http_server_requests_seconds_bucket" in promql:
        return "http_latency_p95"
    if 'outcome=~"CLIENT_ERROR|SERVER_ERROR"' in promql:
        return "http_error_rate"
    if "http_server_requests_seconds_count" in promql:
        if "rate(" in promql:
            return "http_request_rate"
        return "http_requests_total"
    return None


@dataclass(frozen=True)
class AdapterBundle:
    prometheus: PrometheusAdapter
    loki: LokiAdapter
    tempo: TempoAdapter
    source_kind: str  # "LIVE" | "FIXTURE_REPLAY"


def build_live_adapters(
    *,
    prometheus_url: str = "http://127.0.0.1:9090",
    loki_url: str = "http://127.0.0.1:3100",
    tempo_url: str = "http://127.0.0.1:3200",
    timeout_sec: float = 5.0,
) -> AdapterBundle:
    return AdapterBundle(
        prometheus=PrometheusAdapter(prometheus_url, timeout_sec=timeout_sec),
        loki=LokiAdapter(loki_url, timeout_sec=timeout_sec),
        tempo=TempoAdapter(tempo_url, timeout_sec=timeout_sec),
        source_kind="LIVE",
    )


def build_replay_adapters(
    fixture: ScenarioTelemetryFixture,
    *,
    use_probe_overrides: bool = False,
) -> AdapterBundle:
    """Wrap raw fixture payloads inside httpx.MockTransport so real Phase 4 adapters execute unmodified."""

    def _prom_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/-/ready":
            return httpx.Response(200, text="ready")
        if path == "/api/v1/targets":
            targets = [
                {"labels": {"service": svc}, "health": "up"}
                for svc in sorted(fixture.prometheus_series.keys())
            ]
            return httpx.Response(200, json={"status": "success", "data": {"activeTargets": targets}})

        promql = request.url.params.get("query", "")
        m_svc = _SVC_RE.search(promql)
        svc = m_svc.group(1) if m_svc else None
        key = _match_metric_key(promql)
        if not svc or not key:
            return httpx.Response(200, json={"status": "success", "data": {"result": []}})

        svc_metrics = fixture.prometheus_series.get(svc, {})
        override_val = fixture.probe_snapshot_overrides.get(svc, {}).get(key) if use_probe_overrides else None

        if path == "/api/v1/query":
            if override_val is not None:
                val = override_val
            elif key in svc_metrics and svc_metrics[key]:
                val = svc_metrics[key][-1]
            else:
                return httpx.Response(200, json={"status": "success", "data": {"result": []}})
            ts = (fixture.base_time_utc + timedelta(seconds=fixture.step_sec * 11)).timestamp()
            return httpx.Response(
                200,
                json={"status": "success", "data": {"result": [{"metric": {"service": svc}, "value": [ts, str(val)]}]}},
            )

        if path == "/api/v1/query_range":
            series = svc_metrics.get(key)
            if not series:
                return httpx.Response(200, json={"status": "success", "data": {"result": []}})
            pairs = [
                [(fixture.base_time_utc + timedelta(seconds=fixture.step_sec * i)).timestamp(), str(v)]
                for i, v in enumerate(series)
            ]
            return httpx.Response(
                200,
                json={"status": "success", "data": {"result": [{"metric": {"service": svc}, "values": pairs}]}},
            )

        return httpx.Response(404, text="not found")

    def _loki_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ready":
            return httpx.Response(200, text="ready")
        if request.url.path != "/loki/api/v1/query_range":
            return httpx.Response(404, text="not found")
        logql = request.url.params.get("query", "")
        m_svc = _SVC_RE.search(logql)
        m_lvl = _LEVEL_RE.search(logql)
        req_svc = m_svc.group(1) if m_svc else None
        req_lvl = m_lvl.group(1) if m_lvl else None
        streams: list[dict[str, Any]] = []
        svcs = [req_svc] if req_svc else sorted(fixture.loki_logs.keys())
        for svc in svcs:
            vals: list[list[str]] = []
            for entry in fixture.loki_logs.get(svc, []):
                lvl = str(entry.get("level", "INFO")).upper()
                if req_lvl and lvl != req_lvl:
                    continue
                ts_ns = int((fixture.base_time_utc + timedelta(seconds=int(entry.get("offset_sec", 120)))).timestamp() * 1e9)
                line = str(entry.get("message", ""))
                if entry.get("trace_id"):
                    line = f"trace_id={entry['trace_id']} span_id={entry.get('span_id', '0000000000000000')} {line}"
                vals.append([str(ts_ns), line])
            if vals:
                streams.append({"stream": {"service": svc, "level": req_lvl or "ERROR"}, "values": vals})
        return httpx.Response(200, json={"status": "success", "data": {"result": streams}})

    trace_by_id = {str(t["traceID"]): t for t in fixture.tempo_traces}

    def _tempo_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/ready":
            return httpx.Response(200, text="ready")
        if path == "/api/search":
            q = request.url.params.get("q", "")
            m_svc = _RESOURCE_SVC_RE.search(q)
            req_svc = m_svc.group(1) if m_svc else None
            summaries: list[dict[str, Any]] = []
            for tr in fixture.tempo_traces:
                svcs_in_trace = {
                    attr["value"]["stringValue"]
                    for b in tr.get("batches", [])
                    for attr in b.get("resource", {}).get("attributes", [])
                    if attr.get("key") == "service.name"
                }
                if req_svc and req_svc not in svcs_in_trace:
                    continue
                # Estimate max durationMs from spans
                max_dur = 0.0
                for b in tr.get("batches", []):
                    for sc in b.get("scopeSpans", []):
                        for sp in sc.get("spans", []):
                            d_ns = int(sp["endTimeUnixNano"]) - int(sp["startTimeUnixNano"])
                            max_dur = max(max_dur, d_ns / 1e6)
                summaries.append(
                    {
                        "traceID": tr["traceID"],
                        "rootServiceName": tr.get("rootServiceName", "unknown"),
                        "rootTraceName": tr.get("rootTraceName", "unknown"),
                        "durationMs": round(max_dur, 2),
                    }
                )
            return httpx.Response(200, json={"traces": summaries})
        if path.startswith("/api/traces/"):
            tid = path.rsplit("/", 1)[-1]
            tr = trace_by_id.get(tid)
            if tr is None:
                return httpx.Response(404, json={"error": "trace not found"})
            return httpx.Response(200, json=tr)
        return httpx.Response(404, text="not found")

    return AdapterBundle(
        prometheus=PrometheusAdapter("http://fixture-prom", transport=httpx.MockTransport(_prom_handler)),
        loki=LokiAdapter("http://fixture-loki", transport=httpx.MockTransport(_loki_handler)),
        tempo=TempoAdapter("http://fixture-tempo", transport=httpx.MockTransport(_tempo_handler)),
        source_kind="FIXTURE_REPLAY",
    )
