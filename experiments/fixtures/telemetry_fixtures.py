from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(frozen=True)
class ScenarioTelemetryFixture:
    """Label-free raw telemetry fixture mimicking Prometheus, Loki, Tempo & Invariants.

    ZERO `ground_truth_*` fields exist here. Adapters translate these raw payloads
    into exact `NormalizedSignal` / `ParsedTrace` / `BusinessObservation` objects
    consumed by the unmodified AURA-Ops Detection, RCA, Diagnostics, and Invariant engines.
    """

    scenario_id: str
    base_time_utc: datetime
    step_sec: int
    # {service_name: {prometheus_metric_key: [float_values...]}}
    prometheus_series: dict[str, dict[str, list[float]]]
    # {service_name: [{"level": "ERROR", "message": "...", "trace_id": "...", "span_id": "...", "offset_sec": int}]}
    loki_logs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    # List of OTLP-style Tempo trace payloads (parsed by real TempoAdapter._parse_otlp_trace!)
    tempo_traces: list[dict[str, Any]] = field(default_factory=list)
    # Optional Phase 8 business observation dicts (evaluated by real InvariantEvaluationEngine!)
    invariant_observations: list[dict[str, Any]] = field(default_factory=list)
    # Optional probe outcome overrides ONLY for deterministic simulation of active checks (F12)
    # Never includes ground-truth fault labels!
    probe_snapshot_overrides: dict[str, dict[str, float]] = field(default_factory=dict)
    # Optional simulated recovery scenario string (e.g. "SIMULATED_SUCCESS")
    simulation_scenario: str = "SIMULATED_SUCCESS"
    # Optional HTTP/infra context for behavioral-only checks
    http_status_observed: int | None = None
    infrastructure_status: str = "NORMAL"


_BASE = datetime(2026, 12, 26, 6, 0, 0, tzinfo=timezone.utc)


def _normal_svc_metrics(
    *,
    cpu: float = 0.18,
    heap: float = 180_000_000.0,
    threads: float = 42.0,
    req_rate: float = 1.2,
    err_rate: float = 0.005,
    lat_p95: float = 0.14,
    hk_active: float = 2.0,
    hk_max: float = 10.0,
    up: float = 1.0,
    include_db: bool = True,
    n: int = 12,
) -> dict[str, list[float]]:
    data: dict[str, list[float]] = {
        "service_up": [up] * n,
        "process_cpu_usage": [cpu] * n,
        "jvm_heap_used_bytes": [heap] * n,
        "jvm_threads_live": [threads] * n,
        "http_request_rate": [req_rate] * n,
        "http_error_rate": [err_rate] * n,
        "http_latency_p95": [lat_p95] * n,
    }
    if include_db:
        data["hikaricp_connections_active"] = [hk_active] * n
        data["hikaricp_connections_max"] = [hk_max] * n
    return data


def _otlp_trace(
    trace_id: str,
    root_svc: str,
    root_op: str,
    spans: list[tuple[str, str | None, str, str, float, bool]],
) -> dict[str, Any]:
    """Build an OTLP trace payload compatible with TempoAdapter._parse_otlp_trace."""
    t0_ns = int(_BASE.timestamp() * 1e9)
    batches_by_svc: dict[str, list[dict[str, Any]]] = {}
    for sp_id, parent_id, svc, op, dur_ms, is_err in spans:
        span_obj: dict[str, Any] = {
            "spanId": sp_id,
            "name": op,
            "startTimeUnixNano": str(t0_ns),
            "endTimeUnixNano": str(t0_ns + int(dur_ms * 1e6)),
            "status": {"code": 2 if is_err else 1},
        }
        if parent_id:
            span_obj["parentSpanId"] = parent_id
        batches_by_svc.setdefault(svc, []).append(span_obj)

    return {
        "traceID": trace_id,
        "rootServiceName": root_svc,
        "rootTraceName": root_op,
        "batches": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": svc}}]},
                "scopeSpans": [{"spans": sp_list}],
            }
            for svc, sp_list in batches_by_svc.items()
        ],
    }


FIXTURE_SCENARIO_PAYLOADS: dict[str, ScenarioTelemetryFixture] = {
    "F02": ScenarioTelemetryFixture(
        scenario_id="F02",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "catalog-service": {
                **_normal_svc_metrics(n=12),
                "process_cpu_usage": [0.16, 0.17, 0.18, 0.17, 0.19, 0.18, 0.17, 0.18, 0.20, 0.21, 0.93, 0.96],
            },
            "booking-service": _normal_svc_metrics(n=12),
        },
        loki_logs={"catalog-service": []},
        tempo_traces=[
            _otlp_trace(
                "02020202020202020202020202020202",
                "catalog-service",
                "GET /api/catalog/movies",
                [("aaaa000000000001", None, "catalog-service", "GET /api/catalog/movies", 180.0, False)],
            )
        ],
    ),
    "F03": ScenarioTelemetryFixture(
        scenario_id="F03",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "booking-service": {
                **_normal_svc_metrics(n=12),
                "jvm_heap_used_bytes": [
                    1.9e8, 1.95e8, 2.0e8, 2.05e8, 1.98e8, 2.02e8,
                    2.04e8, 2.10e8, 2.15e8, 2.20e8, 6.4e8, 7.1e8,
                ],
            },
            "catalog-service": _normal_svc_metrics(n=12),
        },
        loki_logs={"booking-service": []},
        tempo_traces=[],
    ),
    "F04": ScenarioTelemetryFixture(
        scenario_id="F04",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "booking-service": {
                **_normal_svc_metrics(n=12, up=1.0),
                "service_up": [1.0] * 10 + [0.0, 0.0],
                "http_error_rate": [0.005] * 10 + [0.8, 0.95],
                "http_request_rate": [1.2] * 10 + [1.2, 1.2],
            },
            "catalog-service": _normal_svc_metrics(n=12),
            "notification-service": _normal_svc_metrics(n=12, include_db=False),
        },
        loki_logs={
            "booking-service": [
                {
                    "level": "ERROR",
                    "message": "Connection refused: booking-service unreachable on health probe",
                    "offset_sec": 150,
                }
            ]
        },
        tempo_traces=[],
        simulation_scenario="SIMULATED_SUCCESS",
    ),
    "F05": ScenarioTelemetryFixture(
        scenario_id="F05",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "catalog-service": {
                **_normal_svc_metrics(n=12),
                "http_latency_p95": [0.14, 0.15, 0.13, 0.16, 0.14, 0.15, 0.15, 0.14, 0.16, 0.18, 1.85, 2.15],
            },
            "booking-service": _normal_svc_metrics(n=12),
        },
        loki_logs={},
        tempo_traces=[
            _otlp_trace(
                "05050505050505050505050505050505",
                "catalog-service",
                "GET /api/catalog/movies/1",
                [
                    ("bbbb000000000001", None, "catalog-service", "GET /api/catalog/movies/1", 1950.0, False),
                    ("bbbb000000000002", "bbbb000000000001", "booking-service", "GET /api/bookings/internal/active-count", 1800.0, False),
                ],
            )
        ],
    ),
    "F06": ScenarioTelemetryFixture(
        scenario_id="F06",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "booking-service": {
                **_normal_svc_metrics(n=12),
                "hikaricp_connections_active": [2.0, 2.0, 2.0, 2.0, 3.0, 2.0, 2.0, 3.0, 4.0, 5.0, 9.0, 10.0],
                "hikaricp_connections_max": [10.0] * 12,
                "http_latency_p95": [0.14] * 10 + [1.2, 1.5],
            },
            "catalog-service": _normal_svc_metrics(n=12),
        },
        loki_logs={
            "booking-service": [
                {
                    "level": "ERROR",
                    "message": "HikariPool-1 - Connection is not available, request timed out after 3000ms",
                    "offset_sec": 160,
                }
            ]
        },
        tempo_traces=[],
    ),
    "F07": ScenarioTelemetryFixture(
        scenario_id="F07",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "booking-service": _normal_svc_metrics(n=12, lat_p95=0.95),
            "catalog-service": _normal_svc_metrics(n=12, lat_p95=0.65),
        },
        loki_logs={
            "booking-service": [
                {
                    "level": "WARN",
                    "message": "SQLException slow query execution observed on booking table",
                    "offset_sec": 150,
                }
            ]
        },
        tempo_traces=[
            _otlp_trace(
                "07070707070707070707070707070707",
                "booking-service",
                "GET /api/bookings/booked-seats",
                [
                    ("cccc000000000001", None, "booking-service", "GET /api/bookings/booked-seats", 1420.0, False),
                    ("cccc000000000002", "cccc000000000001", "mysql-db", "SELECT seat_no FROM booking WHERE showtime_id=?", 1350.0, False),
                ],
            )
        ],
    ),
    "F08": ScenarioTelemetryFixture(
        scenario_id="F08",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "catalog-service": {
                **_normal_svc_metrics(n=12),
                "http_latency_p95": [0.16] * 10 + [2.4, 2.7],
                "http_error_rate": [0.005] * 10 + [0.15, 0.22],
                "http_request_rate": [1.2] * 12,
            },
            "booking-service": {
                **_normal_svc_metrics(n=12),
                "http_error_rate": [0.005] * 10 + [0.4, 0.5],
            },
        },
        loki_logs={
            "catalog-service": [
                {
                    "level": "ERROR",
                    "message": "RestClientException: 503 Service Unavailable calling booking-service",
                    "offset_sec": 160,
                }
            ]
        },
        tempo_traces=[
            _otlp_trace(
                "08080808080808080808080808080808",
                "catalog-service",
                "PUT /api/catalog/owner/theaters/1/screen-layout",
                [
                    ("dddd000000000001", None, "catalog-service", "PUT /screen-layout", 2500.0, True),
                    ("dddd000000000002", "dddd000000000001", "booking-service", "GET /api/bookings/internal/active-count", 2400.0, True),
                ],
            )
        ],
    ),
    "F09": ScenarioTelemetryFixture(
        scenario_id="F09",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "payment-service": {
                **_normal_svc_metrics(n=12),
                "http_request_rate": [1.0] * 12,
                "http_error_rate": [0.004, 0.005, 0.004, 0.006, 0.005, 0.005, 0.004, 0.006, 0.005, 0.005, 0.36, 0.44],
            },
            "booking-service": _normal_svc_metrics(n=12),
        },
        loki_logs={
            "payment-service": [
                {
                    "level": "ERROR",
                    "message": "NullPointerException: HTTP 500 Internal Server Error during order verify",
                    "offset_sec": 165,
                }
            ]
        },
        tempo_traces=[
            _otlp_trace(
                "09090909090909090909090909090909",
                "payment-service",
                "POST /api/payments/razorpay/verify",
                [("eeee000000000001", None, "payment-service", "POST /verify", 420.0, True)],
            )
        ],
    ),
    "F10": ScenarioTelemetryFixture(
        scenario_id="F10",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "api-gateway": _normal_svc_metrics(n=12, include_db=False, cpu=0.14, lat_p95=0.12, err_rate=0.0),
            "booking-service": _normal_svc_metrics(n=12, cpu=0.15, lat_p95=0.14, err_rate=0.0),
        },
        loki_logs={},
        tempo_traces=[],
        invariant_observations=[
            {
                "invariant_code": "INV-06",
                "service_name": "api-gateway",
                "workflow": "gateway_security",
                "workflow_ref": "fixture-f10",
                "payload": {"gateway_internal_http_status": 200},
                "source_type": "FIXTURE",
                "external_ref": "fixture://phase12d/F10/INV-06",
                "http_status": 200,
                "infrastructure_status": "NORMAL",
            }
        ],
        http_status_observed=200,
        infrastructure_status="NORMAL",
    ),
    "F11": ScenarioTelemetryFixture(
        scenario_id="F11",
        base_time_utc=_BASE,
        step_sec=15,
        prometheus_series={
            "booking-service": _normal_svc_metrics(n=12, cpu=0.16, lat_p95=0.15, err_rate=0.0),
            "catalog-service": _normal_svc_metrics(n=12, cpu=0.14, lat_p95=0.12, err_rate=0.0),
        },
        loki_logs={},
        tempo_traces=[],
        invariant_observations=[
            {
                "invariant_code": "INV-01",
                "service_name": "booking-service",
                "workflow": "booking",
                "workflow_ref": "fixture-f11",
                "payload": {
                    "booking_confirmed": True,
                    "booking_record_exists": False,
                    "seat_lock_consistent": False,
                    "seat_locks": [],
                },
                "source_type": "FIXTURE",
                "external_ref": "fixture://phase12d/F11/INV-01",
                "http_status": 200,
                "infrastructure_status": "NORMAL",
            }
        ],
        http_status_observed=200,
        infrastructure_status="NORMAL",
    ),
    "F12": ScenarioTelemetryFixture(
        scenario_id="F12",
        base_time_utc=_BASE,
        step_sec=15,
        # Intentionally ambiguous: zero sharp metric spikes, no error logs, no slow traces
        # -> forces real RcaEngine into INSUFFICIENT_EVIDENCE / tied baseline candidates
        # so active diagnostics genuinely selects read-only probes under IG/Cost!
        prometheus_series={
            "catalog-service": _normal_svc_metrics(n=12, cpu=0.35, heap=2.1e8, lat_p95=0.45, err_rate=0.01, hk_active=5.0, hk_max=10.0),
            "booking-service": _normal_svc_metrics(n=12, cpu=0.30, lat_p95=0.42, err_rate=0.01),
        },
        loki_logs={},
        tempo_traces=[],
        # Simulated probe readings when active probes query snapshot values
        probe_snapshot_overrides={
            "catalog-service": {
                "service_up": 1.0,
                "hikaricp_connections_active": 9.5,
                "hikaricp_connections_max": 10.0,
                "process_cpu_usage": 0.34,
                "jvm_heap_used_bytes": 210_000_000.0,
                "http_error_rate": 0.01,
                "http_request_rate": 1.2,
            }
        },
    ),
}


def get_fixture_payload(scenario_id: str) -> ScenarioTelemetryFixture:
    if scenario_id not in FIXTURE_SCENARIO_PAYLOADS:
        raise KeyError(f"No telemetry fixture registered for scenario '{scenario_id}'.")
    return FIXTURE_SCENARIO_PAYLOADS[scenario_id]
