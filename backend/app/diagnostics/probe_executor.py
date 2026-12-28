from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..adapters import (
    AdapterQueryError,
    AdapterUnavailableError,
    LokiAdapter,
    PrometheusAdapter,
    TempoAdapter,
)
from ..core.redaction import redact_text
from .cost_estimator import DiagnosticCostEstimator
from .probe_base import ProbeDefinition, ProbeExecStatus, ProbeOutcome


@dataclass(frozen=True)
class ProbeExecutionOutcome:
    probe_code: str
    target_service: str
    exec_status: ProbeExecStatus
    outcome_label: ProbeOutcome
    summary_redacted: str
    external_ref: str
    latency_ms: float
    request_count: int
    volume_bytes: int
    measured_cost: float
    observed_at: datetime


class ReadOnlyProbeExecutor:
    """Executes ONLY allowlisted read-only diagnostic probes through Phase 4 adapters."""

    def __init__(
        self,
        *,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
        cost_estimator: DiagnosticCostEstimator | None = None,
        evidence_collector=None,
    ) -> None:
        self.prometheus = prometheus
        self.loki = loki
        self.tempo = tempo
        self.cost_estimator = cost_estimator or DiagnosticCostEstimator()
        self.evidence_collector = evidence_collector
        self._rate_lock = threading.Lock()
        self._call_times: dict[str, deque[float]] = {}

    def _check_and_record_rate_limit(self, probe: ProbeDefinition) -> bool:
        now_m = time.monotonic()
        with self._rate_lock:
            dq = self._call_times.setdefault(probe.probe_code, deque())
            while dq and (now_m - dq[0]) > 60.0:
                dq.popleft()
            if len(dq) >= probe.max_calls_per_minute:
                return False
            dq.append(now_m)
            return True

    def execute(self, probe: ProbeDefinition, *, target_service: str) -> ProbeExecutionOutcome:
        if not probe.is_read_only:
            raise ValueError(f"Refusing to execute non-read-only probe '{probe.probe_code}'.")
        if probe.estimated_cost <= 0.0:
            raise ValueError(f"Probe '{probe.probe_code}' cost must be strictly positive.")
        t0 = time.perf_counter()
        now = datetime.now(timezone.utc)
        if not self._check_and_record_rate_limit(probe):
            return ProbeExecutionOutcome(
                probe_code=probe.probe_code,
                target_service=target_service,
                exec_status=ProbeExecStatus.RATE_LIMITED,
                outcome_label=ProbeOutcome.INCONCLUSIVE,
                summary_redacted=f"Probe '{probe.probe_code}' rate-limited ({probe.max_calls_per_minute}/min).",
                external_ref=f"probe://{probe.probe_code}/{target_service}",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                request_count=0,
                volume_bytes=0,
                measured_cost=0.0,
                observed_at=now,
            )
        req_count = 1
        vol_bytes = 0
        ext_ref = f"probe://{probe.probe_code}/{target_service}"

        try:
            if probe.probe_code == "probe_service_health":
                sig = self.prometheus.query_instant(target_service, "service_up")
                ext_ref = sig.external_ref
                vol_bytes = len(sig.summary_redacted.encode("utf-8"))
                if not sig.is_available or sig.metric_value is None:
                    # Honest native TCP fallback in No-Docker (no Prometheus) mode
                    from ..core.config import get_settings
                    from ..services.service_registry import VERIFIED_CINEBOOK_SERVICES
                    import socket

                    cfg = get_settings()
                    spec = next((x for x in VERIFIED_CINEBOOK_SERVICES if x["name"] == target_service), None)
                    port = spec.get("port") if spec else None
                    if cfg.health_native_probe_fallback and port:
                        host = cfg.health_native_probe_host
                        t_p = time.perf_counter()
                        try:
                            with socket.create_connection((host, int(port)), timeout=0.6):
                                lat_ms = round((time.perf_counter() - t_p) * 1000.0, 2)
                            ext_ref = f"probe://native_tcp_probe/{target_service}:{port}"
                            exec_st = ProbeExecStatus.SUCCESS
                            out_lbl = ProbeOutcome.ELEVATED if lat_ms >= 200.0 else ProbeOutcome.NORMAL
                            msg = f"{target_service} native TCP {host}:{port} reachable ({lat_ms} ms; no Prometheus)"
                            vol_bytes = len(msg.encode("utf-8"))
                        except OSError as exc:
                            lat_ms = round((time.perf_counter() - t_p) * 1000.0, 2)
                            ext_ref = f"probe://native_tcp_probe/{target_service}:{port}"
                            exec_st = ProbeExecStatus.SUCCESS
                            out_lbl = ProbeOutcome.CRITICAL
                            msg = f"{target_service} native TCP {host}:{port} unreachable ({type(exc).__name__}, {lat_ms} ms)"
                            vol_bytes = len(msg.encode("utf-8"))
                    else:
                        exec_st, out_lbl, msg = ProbeExecStatus.UNAVAILABLE, ProbeOutcome.INCONCLUSIVE, "scrape availability missing"
                elif float(sig.metric_value) >= 1.0:
                    exec_st, out_lbl, msg = ProbeExecStatus.SUCCESS, ProbeOutcome.NORMAL, f"{target_service} up=1"
                else:
                    exec_st, out_lbl, msg = ProbeExecStatus.SUCCESS, ProbeOutcome.CRITICAL, f"{target_service} up=0 (unreachable)"

            elif probe.probe_code == "probe_hikari_pool":
                active = self.prometheus.query_instant(target_service, "hikaricp_connections_active")
                maximum = self.prometheus.query_instant(target_service, "hikaricp_connections_max")
                req_count = 2
                ext_ref = active.external_ref
                vol_bytes = len(active.summary_redacted.encode("utf-8")) + len(maximum.summary_redacted.encode("utf-8"))
                if not active.is_available or not maximum.is_available or maximum.metric_value in (None, 0):
                    exec_st, out_lbl, msg = ProbeExecStatus.INCONCLUSIVE, ProbeOutcome.INCONCLUSIVE, f"{target_service} HikariCP metrics unavailable"
                else:
                    util = float(active.metric_value) / float(maximum.metric_value)
                    if util >= 0.90:
                        out_lbl = ProbeOutcome.CRITICAL
                    elif util >= 0.70:
                        out_lbl = ProbeOutcome.ELEVATED
                    else:
                        out_lbl = ProbeOutcome.NORMAL
                    exec_st = ProbeExecStatus.SUCCESS
                    msg = f"{target_service} HikariCP utilization={util:.2f} ({active.metric_value}/{maximum.metric_value})"

            elif probe.probe_code == "probe_jvm_resources":
                cpu = self.prometheus.query_instant(target_service, "process_cpu_usage")
                heap = self.prometheus.query_instant(target_service, "jvm_heap_used_bytes")
                req_count = 2
                ext_ref = cpu.external_ref
                vol_bytes = len(cpu.summary_redacted.encode("utf-8")) + len(heap.summary_redacted.encode("utf-8"))
                if not cpu.is_available or cpu.metric_value is None:
                    exec_st, out_lbl, msg = ProbeExecStatus.INCONCLUSIVE, ProbeOutcome.INCONCLUSIVE, f"{target_service} CPU metric unavailable"
                else:
                    c_val = float(cpu.metric_value)
                    if c_val >= 0.90:
                        out_lbl = ProbeOutcome.CRITICAL
                    elif c_val >= 0.70:
                        out_lbl = ProbeOutcome.ELEVATED
                    else:
                        out_lbl = ProbeOutcome.NORMAL
                    exec_st = ProbeExecStatus.SUCCESS
                    msg = f"{target_service} cpu={c_val:.4f}, heap_bytes={heap.metric_value}"

            elif probe.probe_code == "probe_http_error_dist":
                err = self.prometheus.query_instant(target_service, "http_error_rate")
                req = self.prometheus.query_instant(target_service, "http_request_rate")
                req_count = 2
                ext_ref = err.external_ref
                vol_bytes = len(err.summary_redacted.encode("utf-8")) + len(req.summary_redacted.encode("utf-8"))
                if not err.is_available or err.metric_value is None:
                    exec_st, out_lbl, msg = ProbeExecStatus.SUCCESS, ProbeOutcome.NORMAL, f"{target_service} zero 4xx/5xx error series emitted"
                else:
                    e_val = float(err.metric_value)
                    r_val = float(req.metric_value) if (req.is_available and req.metric_value) else 0.0
                    ratio = (e_val / r_val) if r_val > 0 else 0.0
                    out_lbl = ProbeOutcome.CRITICAL if ratio >= 0.15 else (ProbeOutcome.ELEVATED if ratio >= 0.05 else ProbeOutcome.NORMAL)
                    exec_st = ProbeExecStatus.SUCCESS
                    msg = f"{target_service} err_rate={e_val:.4f}/s, req_rate={r_val:.4f}/s, ratio={ratio:.3f}"

            elif probe.probe_code == "probe_exception_logs":
                logs = self.loki.query_logs(
                    service=target_service,
                    severity="ERROR",
                    start_utc=now - timedelta(minutes=15),
                    end_utc=now,
                    limit=20,
                )
                ext_ref = f"loki://query_range?service={target_service}&level=ERROR"
                vol_bytes = sum(len(l.summary_redacted.encode("utf-8")) for l in logs)
                cnt = len(logs)
                out_lbl = ProbeOutcome.CRITICAL if cnt >= 10 else (ProbeOutcome.ELEVATED if cnt >= 1 else ProbeOutcome.NORMAL)
                exec_st = ProbeExecStatus.SUCCESS
                msg = f"{target_service} recent ERROR logs={cnt}"

            elif probe.probe_code == "probe_detailed_traces":
                traces = self.tempo.search_traces(service=target_service, limit=6)
                req_count = 1
                business = [t for t in traces if "actuator" not in str(t.get("rootTraceName", "")).lower()]
                ext_ref = f"tempo://search?service={target_service}"
                vol_bytes = len(str(business).encode("utf-8"))
                if not business:
                    exec_st, out_lbl, msg = ProbeExecStatus.INCONCLUSIVE, ProbeOutcome.INCONCLUSIVE, f"{target_service} no recent non-Actuator business traces"
                else:
                    max_ms = max(float(t.get("durationMs", 0.0) or 0.0) for t in business)
                    out_lbl = ProbeOutcome.CRITICAL if max_ms >= 3000 else (ProbeOutcome.ELEVATED if max_ms >= 1000 else ProbeOutcome.NORMAL)
                    exec_st = ProbeExecStatus.SUCCESS
                    msg = f"{target_service} business_traces={len(business)}, max_duration_ms={max_ms:.1f}"

            elif probe.metadata.get("invariant_code") is not None:
                inv_code = str(probe.metadata["invariant_code"])
                if self.evidence_collector is None:
                    exec_st, out_lbl, msg = (
                        ProbeExecStatus.UNAVAILABLE,
                        ProbeOutcome.INCONCLUSIVE,
                        f"Behavioral collector unavailable for {inv_code}",
                    )
                else:
                    from ..invariants import EvaluationStatus, InvariantEvaluationEngine, InvariantRegistry

                    inv_reg = InvariantRegistry()
                    inv_def = inv_reg.get(inv_code)
                    if inv_def is None:
                        exec_st, out_lbl, msg = (
                            ProbeExecStatus.UNAVAILABLE,
                            ProbeOutcome.INCONCLUSIVE,
                            f"Unknown invariant '{inv_code}'",
                        )
                    else:
                        obs = self.evidence_collector.collect(inv_def)
                        ev_res = InvariantEvaluationEngine(registry=inv_reg).evaluate(inv_def, obs)
                        ext_ref = obs.external_ref or f"invariant://{inv_code}"
                        vol_bytes = len(ev_res.observed_summary.encode("utf-8"))
                        if ev_res.status == EvaluationStatus.PASSED:
                            exec_st, out_lbl = ProbeExecStatus.SUCCESS, ProbeOutcome.NORMAL
                        elif ev_res.status == EvaluationStatus.FAILED:
                            exec_st, out_lbl = ProbeExecStatus.SUCCESS, ProbeOutcome.CRITICAL
                        else:
                            exec_st, out_lbl = ProbeExecStatus.INCONCLUSIVE, ProbeOutcome.INCONCLUSIVE
                        msg = f"[{inv_code} | LIKELIHOOD_UNAVAILABLE] {ev_res.status.value}: {ev_res.explanation}"

            else:
                exec_st, out_lbl, msg = ProbeExecStatus.UNAVAILABLE, ProbeOutcome.INCONCLUSIVE, f"Probe '{probe.probe_code}' not registered for execution"

        except AdapterUnavailableError:
            exec_st, out_lbl, msg = ProbeExecStatus.UNAVAILABLE, ProbeOutcome.INCONCLUSIVE, "Telemetry backend unavailable during probe"
        except AdapterQueryError:
            exec_st, out_lbl, msg = ProbeExecStatus.FAILED, ProbeOutcome.INCONCLUSIVE, "Telemetry query rejected during probe"

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        measured_cost = self.cost_estimator.measure_actual_cost(
            latency_ms=latency_ms,
            request_count=req_count,
            volume_bytes=vol_bytes,
        )
        return ProbeExecutionOutcome(
            probe_code=probe.probe_code,
            target_service=target_service,
            exec_status=exec_st,
            outcome_label=out_lbl,
            summary_redacted=redact_text(msg, 500),
            external_ref=ext_ref,
            latency_ms=latency_ms,
            request_count=req_count,
            volume_bytes=vol_bytes,
            measured_cost=measured_cost,
            observed_at=now,
        )
