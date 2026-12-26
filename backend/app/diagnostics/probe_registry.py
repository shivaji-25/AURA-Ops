from __future__ import annotations

from .probe_base import ProbeDefinition

# Verified, strictly read-only probes grounded in existing Phase 3/4 adapters.
# Distinguishes ADDITIONAL_TELEMETRY (querying existing Prom/Loki/Tempo stores)
# from ACTIVE_CHECK (live HTTP health/reachability checks).
DEFAULT_PROBE_DEFINITIONS: list[ProbeDefinition] = [
    ProbeDefinition(
        probe_code="probe_hikari_pool",
        name="Detailed HikariCP Pool Statistics",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="PROMETHEUS",
        applicable_categories=("DB_POOL_EXHAUSTION", "SLOW_DATABASE", "DOWNSTREAM_LATENCY"),
        purpose="Query HikariCP active/max database connection utilization.",
        estimated_cost=1.2,
        timeout_sec=5.0,
        cooldown_sec=30,
        metadata={"metric_key": "hikaricp_connections_active", "max_key": "hikaricp_connections_max"},
    ),
    ProbeDefinition(
        probe_code="probe_jvm_resources",
        name="JVM CPU, Heap & Thread Snapshot",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="PROMETHEUS",
        applicable_categories=("CPU_SATURATION", "MEMORY_PRESSURE", "EXCESSIVE_LOAD"),
        purpose="Fetch current process CPU ratio, JVM heap bytes, and live thread count.",
        estimated_cost=1.3,
        timeout_sec=5.0,
        cooldown_sec=30,
        metadata={"metric_key": "process_cpu_usage"},
    ),
    ProbeDefinition(
        probe_code="probe_http_error_dist",
        name="HTTP Error Ratio & Throughput Check",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="PROMETHEUS",
        applicable_categories=("APP_EXCEPTION", "EXCESSIVE_LOAD", "DEPENDENCY_FAILURE"),
        purpose="Evaluate recent 1m HTTP 4xx/5xx error rate and request rate.",
        estimated_cost=1.1,
        timeout_sec=5.0,
        cooldown_sec=30,
        metadata={"metric_key": "http_error_rate"},
    ),
    ProbeDefinition(
        probe_code="probe_exception_logs",
        name="Focused Exception Log Query",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="LOKI",
        applicable_categories=("APP_EXCEPTION", "DB_POOL_EXHAUSTION", "DEPENDENCY_FAILURE", "NETWORK_DELAY"),
        purpose="Query recent WARN/ERROR application logs with secret/PII redaction.",
        estimated_cost=1.8,
        timeout_sec=5.0,
        cooldown_sec=45,
        metadata={"severity": "ERROR"},
    ),
    ProbeDefinition(
        probe_code="probe_detailed_traces",
        name="Detailed Distributed Trace Retrieval",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="TEMPO",
        applicable_categories=("DOWNSTREAM_LATENCY", "SLOW_DATABASE", "NETWORK_DELAY", "DEPENDENCY_FAILURE"),
        purpose="Inspect recent non-Actuator business traces for downstream delay and SQL spans.",
        estimated_cost=2.5,
        timeout_sec=5.0,
        cooldown_sec=60,
        metadata={"max_traces": 3},
    ),
    ProbeDefinition(
        probe_code="probe_service_health",
        name="Internal Service Availability Check",
        probe_kind="ACTIVE_CHECK",
        adapter_type="HTTP_HEALTH",
        applicable_categories=("SERVICE_UNAVAILABLE", "DEPENDENCY_FAILURE", "NETWORK_DELAY"),
        purpose="Check Prometheus scrape availability (`up`) for the target service.",
        estimated_cost=0.8,
        timeout_sec=3.0,
        cooldown_sec=15,
        metadata={"metric_key": "service_up"},
    ),
]


class ProbeRegistry:
    def __init__(self, probes: list[ProbeDefinition] | None = None, *, include_behavioral: bool = False) -> None:
        if probes is not None:
            items = list(probes)
        else:
            items = list(DEFAULT_PROBE_DEFINITIONS)
            if include_behavioral:
                from ..invariants.diagnostics_integration import BEHAVIORAL_DIAGNOSTIC_PROBES

                items.extend(BEHAVIORAL_DIAGNOSTIC_PROBES)
        self._probes: dict[str, ProbeDefinition] = {}
        for p in items:
            if not p.is_read_only:
                raise ValueError(f"Probe '{p.probe_code}' must be read-only.")
            if p.estimated_cost <= 0.0:
                raise ValueError(f"Probe '{p.probe_code}' cost must be strictly positive.")
            if p.timeout_sec <= 0.0:
                raise ValueError(f"Probe '{p.probe_code}' timeout must be strictly positive.")
            self._probes[p.probe_code] = p

    @classmethod
    def with_behavioral_probes(cls) -> "ProbeRegistry":
        return cls(include_behavioral=True)

    def list_all(self) -> list[ProbeDefinition]:
        return list(self._probes.values())

    def get(self, probe_code: str) -> ProbeDefinition | None:
        return self._probes.get(probe_code)
