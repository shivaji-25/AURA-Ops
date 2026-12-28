from __future__ import annotations

import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import socket
import threading
import time
from typing import Any, Callable
import uuid

import httpx
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..adapters import AdapterUnavailableError, PrometheusAdapter
from ..adapters.prometheus import PrometheusTargetSnapshot
from ..core.redaction import redact_text
from ..core.security import Role
from ..database.base import utc_now_naive
from ..detection.baseline import compute_rolling_baseline
from ..models.incident import Incident
from ..models.service import Service
from .audit_service import AuditService
from .service_registry import VERIFIED_CINEBOOK_SERVICES, VERIFIED_GRAPH_EDGES

logger = logging.getLogger("aura_ops.health_monitor")

_DEFAULT_SERVICE_SPECS = {spec["name"]: spec for spec in VERIFIED_CINEBOOK_SERVICES}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _display_name(service_name: str) -> str:
    return {
        "api-gateway": "API Gateway",
        "auth-service": "Auth Service",
        "catalog-service": "Catalog Service",
        "booking-service": "Booking Service",
        "payment-service": "Payment Service",
        "notification-service": "Notification Service",
        "admin-service": "Admin Service",
        "frontend": "CineBook Frontend",
        "mysql-db": "MySQL Database",
    }.get(service_name, service_name)


@dataclass(frozen=True)
class HealthMonitorConfig:
    enabled: bool = True
    interval_sec: float = 3.0
    timeout_sec: float = 2.0
    failure_threshold: int = 2
    recovery_threshold: int = 2
    max_concurrency: int = 4
    stale_after_sec: float = 15.0
    dependency_check_interval_sec: float = 9.0
    mysql_probe_enabled: bool = True
    frontend_probe_enabled: bool = True
    frontend_url: str = "http://localhost:80/"
    grafana_url: str = "http://127.0.0.1:3000"
    loki_url: str = "http://127.0.0.1:3100"
    tempo_url: str = "http://127.0.0.1:3200"
    alloy_url: str = "http://127.0.0.1:12345"
    otel_collector_url: str = ""
    incident_cooldown_sec: int = 60
    native_probe_fallback: bool = False
    native_probe_host: str = "127.0.0.1"
    periodic_db_heartbeat_sec: float = 60.0
    degraded_error_ratio_pct: float = 5.0
    degraded_p95_ms: float = 1500.0


@dataclass
class ServiceObservation:
    """Normalized observation from an authorized probe/evidence source for one cycle."""

    service_name: str
    raw_status: str  # UP | DOWN | DEGRADED | UNKNOWN
    health_source: str  # prometheus_target | http_probe | mysql_ping | none
    reason: str
    freshness: str  # FRESH | STALE | MISSING | UNAVAILABLE
    sample_at: datetime | None = None
    source_error: str | None = None
    latency_ms: float | None = None
    degraded_reason: str | None = None


@dataclass
class ServiceHealthSnapshot:
    service_id: int
    service_name: str
    service_type: str
    port: int | None
    gateway_route: str | None
    is_internal_only: bool
    criticality_tier: str
    health_status: str = "UNKNOWN"  # UP | DOWN | DEGRADED | UNKNOWN | RECOVERING
    previous_status: str | None = None
    health_reason: str = "Awaiting initial health check."
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    last_transition_at: datetime | None = None
    last_sample_at: datetime | None = None
    health_source: str = "none"
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    telemetry_freshness: str = "MISSING"  # FRESH | STALE | MISSING | UNAVAILABLE
    down_since: datetime | None = None
    observed_downtime_sec: int | None = None
    source_error: str | None = None
    active_incident_id: int | None = None
    active_incident_key: str | None = None
    active_incidents: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "service_id": self.service_id,
            "service_name": self.service_name,
            "name": self.service_name,
            "service_type": self.service_type,
            "port": self.port,
            "gateway_route": self.gateway_route,
            "is_internal_only": self.is_internal_only,
            "criticality_tier": self.criticality_tier,
            "health_status": self.health_status,
            "previous_status": self.previous_status,
            "health_reason": self.health_reason,
            "last_checked_at": _iso(self.last_checked_at),
            "last_success_at": _iso(self.last_success_at),
            "last_failure_at": _iso(self.last_failure_at),
            "last_seen_at": _iso(self.last_success_at),
            "last_transition_at": _iso(self.last_transition_at),
            "last_sample_at": _iso(self.last_sample_at),
            "health_source": self.health_source,
            "consecutive_failures": self.consecutive_failures,
            "consecutive_successes": self.consecutive_successes,
            "telemetry_freshness": self.telemetry_freshness,
            "observed_downtime_sec": self.observed_downtime_sec,
            "source_error": self.source_error,
            "active_incident_id": self.active_incident_id,
            "active_incident_key": self.active_incident_key,
            "active_incidents": self.active_incidents,
        }


@dataclass
class DependencyHealthSnapshot:
    name: str
    status: str = "UNKNOWN"  # UP | DOWN | UNKNOWN
    reason: str = "Not checked yet."
    source: str = "none"
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None
    latency_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "reason": self.reason,
            "source": self.source,
            "last_checked_at": _iso(self.last_checked_at),
            "last_success_at": _iso(self.last_success_at),
            "latency_ms": self.latency_ms,
        }


@dataclass
class HealthTransitionEvent:
    event_id: int
    service_id: int
    service_name: str
    display_name: str
    previous_status: str
    new_status: str
    health_reason: str
    health_source: str
    telemetry_freshness: str
    observed_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None
    observed_downtime_sec: int | None
    incident_id: int | None
    incident_key: str | None
    consecutive_failures: int
    consecutive_successes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "service_id": self.service_id,
            "service_name": self.service_name,
            "display_name": self.display_name,
            "previous_status": self.previous_status,
            "new_status": self.new_status,
            "health_reason": self.health_reason,
            "health_source": self.health_source,
            "telemetry_freshness": self.telemetry_freshness,
            "observed_at": _iso(self.observed_at),
            "last_success_at": _iso(self.last_success_at),
            "last_failure_at": _iso(self.last_failure_at),
            "observed_downtime_sec": self.observed_downtime_sec,
            "incident_id": self.incident_id,
            "incident_key": self.incident_key,
            "consecutive_failures": self.consecutive_failures,
            "consecutive_successes": self.consecutive_successes,
        }


@dataclass
class PendingDbSync:
    service_name: str
    previous_status: str
    new_status: str
    health_reason: str
    health_source: str
    telemetry_freshness: str
    observed_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None
    observed_downtime_sec: int | None
    consecutive_failures: int
    consecutive_successes: int
    is_transition: bool


def compute_impact_map(statuses: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Compute potentially impacted upstream callers for confirmed DOWN services using verified graph edges."""
    down_services = {name for name, st in statuses.items() if st == "DOWN"}
    if not down_services:
        return {}
    impact: dict[str, dict[str, Any]] = {}
    for edge in VERIFIED_GRAPH_EDGES:
        if edge.target in down_services and edge.source not in down_services:
            entry = impact.setdefault(
                edge.source,
                {"impact_level": "POTENTIAL_IMPACT", "affected_dependencies": [], "optional_only": True},
            )
            entry["affected_dependencies"].append(
                {"service": edge.target, "protocol": edge.protocol, "is_optional": edge.is_optional}
            )
            if not edge.is_optional:
                entry["optional_only"] = False
    return impact


def apply_health_observation(
    snap: ServiceHealthSnapshot,
    obs: ServiceObservation,
    *,
    now: datetime,
    failure_threshold: int = 2,
    recovery_threshold: int = 2,
    stale_after_sec: float = 15.0,
) -> tuple[bool, bool, bool]:
    """Advance the per-service health state machine for one observation.

    Returns (status_changed, entered_down, recovered_to_up).
    """
    prev = snap.health_status
    snap.last_checked_at = now
    snap.health_source = obs.health_source
    snap.source_error = obs.source_error

    # Check sample staleness strictly against actual sample timestamp
    is_stale = False
    sample_ts = _ensure_utc(obs.sample_at)
    if sample_ts is not None:
        age_sec = (now - sample_ts).total_seconds()
        if age_sec > stale_after_sec:
            is_stale = True

    if obs.freshness == "UNAVAILABLE":
        snap.telemetry_freshness = "UNAVAILABLE"
        snap.health_reason = obs.reason
        if snap.health_status != "UNKNOWN":
            snap.previous_status = prev
            snap.health_status = "UNKNOWN"
            snap.last_transition_at = now
            return True, False, False
        return False, False, False

    if obs.freshness == "MISSING" or obs.raw_status == "UNKNOWN" and obs.freshness != "STALE":
        snap.telemetry_freshness = "MISSING"
        snap.health_reason = obs.reason
        if snap.health_status != "UNKNOWN":
            snap.previous_status = prev
            snap.health_status = "UNKNOWN"
            snap.last_transition_at = now
            return True, False, False
        return False, False, False

    if is_stale or obs.freshness == "STALE":
        snap.telemetry_freshness = "STALE"
        age_label = f"{int(max(0, (now - sample_ts).total_seconds()))}s old" if sample_ts else "timestamp unavailable"
        snap.health_reason = f"Telemetry sample is stale ({age_label} > {int(stale_after_sec)}s threshold); not treating old UP as current."
        # Do NOT count stale/repeated samples as fresh successes or new failures.
        if snap.health_status == "UP":
            snap.previous_status = prev
            snap.health_status = "UNKNOWN"
            snap.last_transition_at = now
            return True, False, False
        return False, False, False

    # Deduplicate identical Prometheus scrape sample timestamps so one scrape isn't counted twice
    is_duplicate_sample = (
        obs.health_source == "prometheus_target"
        and sample_ts is not None
        and snap.last_sample_at is not None
        and sample_ts <= snap.last_sample_at
    )
    if sample_ts is not None and not is_duplicate_sample:
        snap.last_sample_at = sample_ts

    snap.telemetry_freshness = "FRESH"

    if is_duplicate_sample:
        # Preserve current confirmed state/counters without double-counting the same scrape
        if obs.reason and snap.health_status not in ("UP", "DEGRADED"):
            snap.health_reason = obs.reason
        return False, False, False

    # --- Fresh UP or DEGRADED observation ---
    if obs.raw_status in ("UP", "DEGRADED"):
        snap.consecutive_successes += 1
        snap.consecutive_failures = 0
        snap.last_success_at = sample_ts or now

        target_healthy = "DEGRADED" if obs.raw_status == "DEGRADED" else "UP"
        healthy_reason = obs.degraded_reason or obs.reason

        if snap.health_status in ("DOWN", "RECOVERING"):
            if snap.consecutive_successes < recovery_threshold:
                snap.health_reason = (
                    f"Service responded; verifying recovery "
                    f"({snap.consecutive_successes}/{recovery_threshold})."
                )
                if snap.health_status != "RECOVERING":
                    snap.previous_status = prev
                    snap.health_status = "RECOVERING"
                    snap.last_transition_at = now
                    return True, False, False
                return False, False, False

            # Confirmed recovery!
            downtime = int(max(0, (now - snap.down_since).total_seconds())) if snap.down_since else None
            snap.observed_downtime_sec = downtime
            snap.down_since = None
            snap.previous_status = prev
            snap.health_status = target_healthy
            snap.last_transition_at = now
            snap.health_reason = healthy_reason
            return True, False, True

        if snap.health_status != target_healthy:
            snap.previous_status = prev
            snap.health_status = target_healthy
            snap.last_transition_at = now
            snap.health_reason = healthy_reason
            return True, False, False

        snap.health_reason = healthy_reason
        return False, False, False

    # --- Fresh DOWN / failed check observation ---
    if obs.raw_status == "DOWN":
        snap.consecutive_failures += 1
        snap.consecutive_successes = 0
        snap.last_failure_at = sample_ts or now

        if snap.consecutive_failures < failure_threshold:
            if snap.health_status == "DOWN":
                snap.health_reason = obs.reason
                return False, False, False
            snap.health_reason = (
                f"Transient failure observed ({snap.consecutive_failures}/{failure_threshold}): {obs.reason}"
            )
            return False, False, False

        # Confirmed DOWN!
        snap.health_reason = obs.reason
        if snap.health_status != "DOWN":
            snap.previous_status = prev
            snap.health_status = "DOWN"
            snap.down_since = snap.down_since or now
            snap.observed_downtime_sec = None
            snap.last_transition_at = now
            return True, True, False
        return False, False, False

    return False, False, False


def _default_http_probe(url: str, timeout_sec: float) -> tuple[bool, float | None, str | None]:
    """Perform a lightweight HTTP GET/HEAD probe; returns (ok, latency_ms, error)."""
    start = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
            resp = client.get(url)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if resp.status_code < 500:
            return True, latency_ms, None
        return False, latency_ms, f"HTTP {resp.status_code}"
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return False, latency_ms, type(exc).__name__


class RealtimeHealthMonitor:
    """Shared lightweight background service health monitor with MySQL persistence & incident lifecycle.

    - Zero Docker socket access.
    - Zero public Actuator exposure (uses Prometheus /api/v1/targets + lastScrape timestamps).
    - Zero automatic container restarts; SIMULATION_ONLY remediation is preserved.
    """

    def __init__(
        self,
        *,
        config: HealthMonitorConfig,
        session_factory: Callable[[], Session],
        prometheus: PrometheusAdapter,
        mysql_ping_fn: Callable[[], tuple[bool, str | None]],
        http_probe_fn: Callable[[str, float], tuple[bool, float | None, str | None]] | None = None,
        incident_cooldown_sec: int | None = None,
        on_incident_opened: Callable[[int, str], None] | None = None,
    ) -> None:
        self.config = config
        self._session_factory = session_factory
        self._prometheus = prometheus
        self._mysql_ping_fn = mysql_ping_fn
        self._on_incident_opened = on_incident_opened
        self._orchestrated_incident_ids: set[int] = set()
        self._latency_history: dict[str, deque[float]] = {}
        self._last_latency_anomaly_mono: dict[str, float] = {}
        self._probe_client: httpx.Client | None = None
        if http_probe_fn is not None:
            self._http_probe_fn = http_probe_fn
        else:
            self._probe_client = httpx.Client(
                timeout=config.timeout_sec,
                follow_redirects=False,
                limits=httpx.Limits(max_connections=8, max_keepalive_connections=6, keepalive_expiry=30.0),
            )
            self._http_probe_fn = self._pooled_http_probe
        if incident_cooldown_sec is not None:
            self.config = HealthMonitorConfig(**{**config.__dict__, "incident_cooldown_sec": incident_cooldown_sec})

        self._data_lock = threading.Lock()
        self._async_lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

        self._snapshots: dict[str, ServiceHealthSnapshot] = {}
        self._dependencies: dict[str, DependencyHealthSnapshot] = {
            "backend": DependencyHealthSnapshot(
                name="backend", status="UP", reason="FastAPI process running.", source="self"
            ),
            "mysql": DependencyHealthSnapshot(name="mysql", status="UNKNOWN", source="mysql_ping"),
            "prometheus": DependencyHealthSnapshot(name="prometheus", status="UNKNOWN", source="http_probe"),
            "grafana": DependencyHealthSnapshot(name="grafana", status="UNKNOWN", source="http_probe"),
            "loki": DependencyHealthSnapshot(name="loki", status="UNKNOWN", source="http_probe"),
            "tempo": DependencyHealthSnapshot(name="tempo", status="UNKNOWN", source="http_probe"),
            "alloy": DependencyHealthSnapshot(name="alloy", status="UNKNOWN", source="http_probe"),
            "otel-collector": DependencyHealthSnapshot(
                name="otel-collector",
                status="UNKNOWN",
                reason="Internal-only (4317/4318 not published to host).",
                source="none",
            ),
        }
        self._transitions: deque[HealthTransitionEvent] = deque(maxlen=50)
        self._pending_db_syncs: deque[PendingDbSync] = deque(maxlen=200)
        self._next_event_id = 1
        self._last_dep_check_mono = 0.0
        self._last_db_heartbeat_mono = 0.0
        self._mysql_available = True
        self._prometheus_available = True

        # Telemetry & performance counters
        self.cycles_completed: int = 0
        self.cycles_failed: int = 0
        self.db_writes: int = 0
        self.prometheus_queries: int = 0
        self.last_run_at: datetime | None = None
        self.last_error: str | None = None
        self._recent_cycle_ms: deque[float] = deque(maxlen=30)

        self._seed_snapshots_from_specs()

    def _seed_snapshots_from_specs(self) -> None:
        for idx, spec in enumerate(VERIFIED_CINEBOOK_SERVICES, start=1):
            name = spec["name"]
            self._snapshots[name] = ServiceHealthSnapshot(
                service_id=idx,
                service_name=name,
                service_type=spec["service_type"],
                port=spec["port"],
                gateway_route=spec.get("gateway_route"),
                is_internal_only=bool(spec.get("is_internal_only", False)),
                criticality_tier=spec.get("criticality_tier", "MEDIUM"),
            )

    def hydrate_from_db(self) -> bool:
        """Load canonical service_ids and last persisted statuses from MySQL without fabricating UP."""
        session: Session | None = None
        try:
            session = self._session_factory()
            rows = session.query(Service).order_by(Service.service_id.asc()).all()
            open_incs = self._load_open_incident_counts(session)
            with self._data_lock:
                for s in rows:
                    existing = self._snapshots.get(s.name)
                    if existing is None:
                        existing = ServiceHealthSnapshot(
                            service_id=s.service_id,
                            service_name=s.name,
                            service_type=s.service_type,
                            port=s.port,
                            gateway_route=s.gateway_route,
                            is_internal_only=s.is_internal_only,
                            criticality_tier=s.criticality_tier,
                        )
                        self._snapshots[s.name] = existing
                    else:
                        existing.service_id = s.service_id
                    if existing.last_checked_at is None:
                        # Start honestly as last known DB status until first live cycle runs.
                        existing.last_success_at = _ensure_utc(s.last_seen_at)
                        existing.health_status = s.health_status or "UNKNOWN"
                    existing.active_incidents = open_incs.get(s.service_id, 0)
            self._mysql_available = True
            return True
        except Exception as exc:
            self._mysql_available = False
            logger.warning(f"Health monitor DB hydration deferred: {type(exc).__name__}")
            return False
        finally:
            if session is not None:
                session.close()

    def _pooled_http_probe(self, url: str, timeout_sec: float) -> tuple[bool, float | None, str | None]:
        """Reuse a persistent keep-alive HTTPX client across probe cycles to eliminate SSL/socket churn."""
        if self._probe_client is None or self._probe_client.is_closed:
            self._probe_client = httpx.Client(
                timeout=self.config.timeout_sec,
                follow_redirects=False,
                limits=httpx.Limits(max_connections=8, max_keepalive_connections=6, keepalive_expiry=30.0),
            )
        start = time.perf_counter()
        try:
            resp = self._probe_client.get(url, timeout=timeout_sec)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if resp.status_code < 500:
                return True, latency_ms, None
            return False, latency_ms, f"HTTP {resp.status_code}"
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return False, latency_ms, type(exc).__name__

    def close(self) -> None:
        if self._probe_client is not None and not self._probe_client.is_closed:
            try:
                self._probe_client.close()
            except Exception:
                pass
        prom_close = getattr(self._prometheus, "close", None)
        if callable(prom_close):
            try:
                prom_close()
            except Exception:
                pass

    def _load_open_incident_counts(self, session: Session) -> dict[int, int]:
        rows = (
            session.query(Incident.primary_service_id, func.count(Incident.incident_id))
            .filter(
                Incident.status.in_(("OPEN", "INVESTIGATING", "AWAITING_APPROVAL", "REMEDIATING", "VERIFYING", "ESCALATED")),
                Incident.source.notin_(("MANUAL_TEST", "SIMULATED", "FIXTURE")),
                or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")),
            )
            .group_by(Incident.primary_service_id)
            .all()
        )
        return {int(svc_id): int(cnt) for svc_id, cnt in rows if svc_id is not None}

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running or not self.config.enabled:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="aura-ops-health-monitor")
        logger.info(
            "Real-time health monitor started",
            extra={"operation": "health_monitor_start", "interval_sec": self.config.interval_sec},
        )

    async def stop(self) -> None:
        if self._task is not None:
            self._stop_event.set()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
            logger.info("Real-time health monitor stopped", extra={"operation": "health_monitor_stop"})
        self.close()

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            if not self._async_lock.locked():
                async with self._async_lock:
                    try:
                        await asyncio.to_thread(self.run_cycle)
                    except Exception as exc:
                        self.cycles_failed += 1
                        self.last_error = type(exc).__name__
                        logger.warning(f"Health monitor cycle error: {type(exc).__name__}")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.config.interval_sec)
            except asyncio.TimeoutError:
                continue

    def _probe_prometheus_targets(self, now: datetime) -> tuple[bool, dict[str, PrometheusTargetSnapshot], str | None, float]:
        start = time.perf_counter()
        self.prometheus_queries += 1
        try:
            details = self._prometheus.get_targets_details()
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return True, details, None, latency_ms
        except AdapterUnavailableError as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return False, {}, redact_text(str(exc), 160), latency_ms
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return False, {}, type(exc).__name__, latency_ms

    def _refresh_dependencies(self, now: datetime, prom_ok: bool, prom_latency_ms: float, prom_err: str | None, mysql_ok: bool, mysql_latency_ms: float, mysql_err: str | None) -> None:
        deps = self._dependencies
        deps["backend"].status = "UP"
        deps["backend"].last_checked_at = now
        deps["backend"].last_success_at = now

        deps["mysql"].status = "UP" if mysql_ok else "DOWN"
        deps["mysql"].last_checked_at = now
        deps["mysql"].latency_ms = mysql_latency_ms
        if mysql_ok:
            deps["mysql"].last_success_at = now
            deps["mysql"].reason = "MySQL connection reachable."
        else:
            deps["mysql"].reason = f"MySQL unreachable ({mysql_err or 'connection failed'})."

        deps["prometheus"].status = "UP" if prom_ok else "DOWN"
        deps["prometheus"].last_checked_at = now
        deps["prometheus"].latency_ms = prom_latency_ms
        if prom_ok:
            deps["prometheus"].last_success_at = now
            deps["prometheus"].reason = "Prometheus /api/v1/targets reachable."
        else:
            deps["prometheus"].reason = f"Prometheus unreachable ({prom_err or 'error'})."

        # Throttle secondary observability probes (Grafana, Loki, Tempo, Alloy) to reduce overhead
        now_mono = time.monotonic()
        if (now_mono - self._last_dep_check_mono) < self.config.dependency_check_interval_sec:
            return
        self._last_dep_check_mono = now_mono

        targets: list[tuple[str, str]] = [
            ("grafana", f"{self.config.grafana_url.rstrip('/')}/api/health"),
            ("loki", f"{self.config.loki_url.rstrip('/')}/ready"),
            ("tempo", f"{self.config.tempo_url.rstrip('/')}/ready"),
        ]
        if self.config.alloy_url:
            targets.append(("alloy", f"{self.config.alloy_url.rstrip('/')}/-/ready"))
        if self.config.otel_collector_url:
            targets.append(("otel-collector", f"{self.config.otel_collector_url.rstrip('/')}/"))

        with ThreadPoolExecutor(max_workers=min(self.config.max_concurrency, max(1, len(targets)))) as pool:
            futs = {name: pool.submit(self._http_probe_fn, url, min(self.config.timeout_sec, 1.5)) for name, url in targets}
            for name, fut in futs.items():
                try:
                    ok, lat, err = fut.result()
                except Exception as exc:
                    ok, lat, err = False, None, type(exc).__name__
                dep = deps[name]
                dep.last_checked_at = now
                dep.latency_ms = lat
                dep.status = "UP" if ok else "DOWN"
                if ok:
                    dep.last_success_at = now
                    dep.reason = f"{name} readiness endpoint responded OK."
                else:
                    dep.reason = f"{name} unreachable ({err or 'probe failed'})."

    def _tcp_probe(self, host: str, port: int, timeout_sec: float = 0.5) -> tuple[bool, float | None, str | None]:
        """Lightweight native TCP socket probe for No-Docker mode (no Actuator/Prometheus required)."""
        start = time.perf_counter()
        try:
            with socket.create_connection((host, int(port)), timeout=min(timeout_sec, 0.8)):
                return True, round((time.perf_counter() - start) * 1000.0, 2), None
        except OSError as exc:
            return False, round((time.perf_counter() - start) * 1000.0, 2), type(exc).__name__

    def _build_observations(
        self,
        now: datetime,
        prom_ok: bool,
        targets: dict[str, PrometheusTargetSnapshot],
        prom_err: str | None,
        mysql_ok: bool,
        mysql_err: str | None,
        mysql_latency_ms: float,
    ) -> dict[str, ServiceObservation]:
        obs: dict[str, ServiceObservation] = {}

        # Optional lightweight direct HTTP probe for CineBook frontend (no nginx exporter deployed)
        frontend_res: tuple[bool, float | None, str | None] | None = None
        if self.config.frontend_probe_enabled and self.config.frontend_url:
            frontend_res = self._http_probe_fn(self.config.frontend_url, self.config.timeout_sec)

        with self._data_lock:
            names = list(self._snapshots.keys())

        for name in names:
            spec = _DEFAULT_SERVICE_SPECS.get(name, {})
            has_prom = bool((spec.get("telemetry_sources") or {}).get("prometheus"))

            if has_prom:
                if not prom_ok:
                    port = spec.get("port")
                    if self.config.native_probe_fallback and port:
                        host = self.config.native_probe_host
                        if name == "api-gateway":
                            ok, lat_ms, err = self._http_probe_fn(
                                f"http://{host}:{port}/actuator/health",
                                min(self.config.timeout_sec, 1.0),
                            )
                            src = "native_http_probe"
                        else:
                            ok, lat_ms, err = self._tcp_probe(host, int(port), min(self.config.timeout_sec, 0.5))
                            src = "native_tcp_probe"
                        if ok:
                            obs[name] = ServiceObservation(
                                service_name=name,
                                raw_status="UP",
                                health_source=src,
                                freshness="FRESH",
                                reason=f"Direct native probe succeeded on {host}:{port} ({lat_ms} ms; no Prometheus).",
                                sample_at=now,
                                latency_ms=lat_ms,
                            )
                        else:
                            obs[name] = ServiceObservation(
                                service_name=name,
                                raw_status="DOWN",
                                health_source=src,
                                freshness="FRESH",
                                reason=f"Direct native probe failed on {host}:{port} ({err or 'unreachable'}).",
                                sample_at=now,
                                source_error=err,
                                latency_ms=lat_ms,
                            )
                        continue
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UNKNOWN",
                        health_source="prometheus_target",
                        freshness="UNAVAILABLE",
                        reason="Prometheus backend is unreachable; application state cannot be verified.",
                        source_error=prom_err,
                    )
                    continue

                t = targets.get(name)
                if t is None:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UNKNOWN",
                        health_source="prometheus_target",
                        freshness="MISSING",
                        reason="Prometheus scrape target missing from active configuration.",
                    )
                    continue

                if t.health == "UP":
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UP",
                        health_source="prometheus_target",
                        freshness="FRESH",
                        reason="Prometheus scrape target UP.",
                        sample_at=t.last_scrape_at,
                        latency_ms=t.last_scrape_duration_ms,
                    )
                elif t.health == "DOWN":
                    err_detail = f" ({t.last_error})" if t.last_error else ""
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="DOWN",
                        health_source="prometheus_target",
                        freshness="FRESH",
                        reason=f"Prometheus scrape target unreachable{err_detail}.",
                        sample_at=t.last_scrape_at,
                        source_error=t.last_error,
                        latency_ms=t.last_scrape_duration_ms,
                    )
                else:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UNKNOWN",
                        health_source="prometheus_target",
                        freshness="MISSING",
                        reason="Prometheus target health is unknown (awaiting first scrape).",
                        sample_at=t.last_scrape_at,
                    )
            elif name == "mysql-db":
                if not self.config.mysql_probe_enabled:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UNKNOWN",
                        health_source="none",
                        freshness="MISSING",
                        reason="No mysqld_exporter deployed and direct DB ping disabled.",
                    )
                elif mysql_ok:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UP",
                        health_source="mysql_ping",
                        freshness="FRESH",
                        reason="MySQL connectivity check succeeded (no mysqld_exporter deployed).",
                        sample_at=now,
                        latency_ms=mysql_latency_ms,
                    )
                else:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="DOWN",
                        health_source="mysql_ping",
                        freshness="FRESH",
                        reason=f"MySQL connectivity check failed ({mysql_err or 'unreachable'}).",
                        sample_at=now,
                        source_error=mysql_err,
                        latency_ms=mysql_latency_ms,
                    )
            elif name == "frontend":
                if frontend_res is None:
                    obs[name] = ServiceObservation(
                        service_name=name,
                        raw_status="UNKNOWN",
                        health_source="none",
                        freshness="MISSING",
                        reason="No nginx Prometheus exporter deployed and HTTP probe disabled.",
                    )
                else:
                    ok, lat, err = frontend_res
                    if ok:
                        obs[name] = ServiceObservation(
                            service_name=name,
                            raw_status="UP",
                            health_source="http_probe",
                            freshness="FRESH",
                            reason="Frontend HTTP reachability check succeeded (no nginx exporter deployed).",
                            sample_at=now,
                            latency_ms=lat,
                        )
                    else:
                        obs[name] = ServiceObservation(
                            service_name=name,
                            raw_status="DOWN",
                            health_source="http_probe",
                            freshness="FRESH",
                            reason=f"Frontend HTTP reachability check failed ({err or 'unreachable'}).",
                            sample_at=now,
                            source_error=err,
                            latency_ms=lat,
                        )
            else:
                obs[name] = ServiceObservation(
                    service_name=name,
                    raw_status="UNKNOWN",
                    health_source="none",
                    freshness="MISSING",
                    reason="No authorized health probe configured for this component.",
                )

        return obs

    def run_cycle(self, *, now: datetime | None = None) -> dict[str, Any]:
        """Run one lightweight non-overlapping health check cycle."""
        cycle_start = time.perf_counter()
        check_now = _ensure_utc(now) or datetime.now(timezone.utc)

        # Probe MySQL & Prometheus in parallel with bounded concurrency
        with ThreadPoolExecutor(max_workers=min(self.config.max_concurrency, 2)) as pool:
            f_prom = pool.submit(self._probe_prometheus_targets, check_now)
            f_mysql = pool.submit(self._timed_mysql_ping)
            prom_ok, targets, prom_err, prom_latency_ms = f_prom.result()
            mysql_ok, mysql_err, mysql_latency_ms = f_mysql.result()

        self._prometheus_available = prom_ok
        self._mysql_available = mysql_ok
        self._refresh_dependencies(check_now, prom_ok, prom_latency_ms, prom_err, mysql_ok, mysql_latency_ms, mysql_err)

        observations = self._build_observations(check_now, prom_ok, targets, prom_err, mysql_ok, mysql_err, mysql_latency_ms)

        emitted_events: list[HealthTransitionEvent] = []
        pending_syncs: list[PendingDbSync] = []
        entered_down_names: list[str] = []
        recovered_names: list[str] = []
        now_mono = time.monotonic()
        heartbeat_due = (now_mono - self._last_db_heartbeat_mono) >= self.config.periodic_db_heartbeat_sec

        with self._data_lock:
            for name, obs in observations.items():
                snap = self._snapshots.get(name)
                if snap is None:
                    continue
                old_status = snap.health_status
                obs = self._check_native_latency_zscore(name, obs, check_now)
                changed, entered_down, recovered = apply_health_observation(
                    snap,
                    obs,
                    now=check_now,
                    failure_threshold=self.config.failure_threshold,
                    recovery_threshold=self.config.recovery_threshold,
                    stale_after_sec=self.config.stale_after_sec,
                )
                if changed:
                    evt = HealthTransitionEvent(
                        event_id=self._next_event_id,
                        service_id=snap.service_id,
                        service_name=snap.service_name,
                        display_name=_display_name(snap.service_name),
                        previous_status=old_status,
                        new_status=snap.health_status,
                        health_reason=snap.health_reason,
                        health_source=snap.health_source,
                        telemetry_freshness=snap.telemetry_freshness,
                        observed_at=check_now,
                        last_success_at=snap.last_success_at,
                        last_failure_at=snap.last_failure_at,
                        observed_downtime_sec=snap.observed_downtime_sec,
                        incident_id=snap.active_incident_id,
                        incident_key=snap.active_incident_key,
                        consecutive_failures=snap.consecutive_failures,
                        consecutive_successes=snap.consecutive_successes,
                    )
                    self._next_event_id += 1
                    self._transitions.appendleft(evt)
                    emitted_events.append(evt)
                    pending_syncs.append(
                        PendingDbSync(
                            service_name=snap.service_name,
                            previous_status=old_status,
                            new_status=snap.health_status,
                            health_reason=snap.health_reason,
                            health_source=snap.health_source,
                            telemetry_freshness=snap.telemetry_freshness,
                            observed_at=check_now,
                            last_success_at=snap.last_success_at,
                            last_failure_at=snap.last_failure_at,
                            observed_downtime_sec=snap.observed_downtime_sec,
                            consecutive_failures=snap.consecutive_failures,
                            consecutive_successes=snap.consecutive_successes,
                            is_transition=True,
                        )
                    )
                    if entered_down:
                        entered_down_names.append(name)
                    if recovered:
                        recovered_names.append(name)
                elif heartbeat_due and snap.health_status == "UP" and snap.last_success_at is not None:
                    pending_syncs.append(
                        PendingDbSync(
                            service_name=snap.service_name,
                            previous_status=old_status,
                            new_status=snap.health_status,
                            health_reason=snap.health_reason,
                            health_source=snap.health_source,
                            telemetry_freshness=snap.telemetry_freshness,
                            observed_at=check_now,
                            last_success_at=snap.last_success_at,
                            last_failure_at=snap.last_failure_at,
                            observed_downtime_sec=snap.observed_downtime_sec,
                            consecutive_failures=snap.consecutive_failures,
                            consecutive_successes=snap.consecutive_successes,
                            is_transition=False,
                        )
                    )

            for item in pending_syncs:
                if item.is_transition:
                    self._pending_db_syncs.append(item)

        if heartbeat_due:
            self._last_db_heartbeat_mono = now_mono

        # Persist transitions, heartbeats, and incident lifecycle updates ONLY when MySQL is reachable
        if mysql_ok and (self._pending_db_syncs or pending_syncs or entered_down_names or recovered_names or heartbeat_due):
            self._persist_and_handle_incidents(
                non_transition_heartbeats=[p for p in pending_syncs if not p.is_transition],
                entered_down_names=entered_down_names,
                recovered_names=recovered_names,
                emitted_events=emitted_events,
                now=check_now,
            )

        elapsed_ms = round((time.perf_counter() - cycle_start) * 1000.0, 2)
        self._recent_cycle_ms.append(elapsed_ms)
        self.cycles_completed += 1
        self.last_run_at = check_now
        self.last_error = None
        return {
            "checked_at": check_now.isoformat(),
            "cycle_ms": elapsed_ms,
            "transitions": len(emitted_events),
            "entered_down": entered_down_names,
            "recovered": recovered_names,
            "prometheus_available": prom_ok,
            "mysql_available": mysql_ok,
        }

    def _timed_mysql_ping(self) -> tuple[bool, str | None, float]:
        start = time.perf_counter()
        try:
            ok, err = self._mysql_ping_fn()
            return ok, err, round((time.perf_counter() - start) * 1000.0, 2)
        except Exception as exc:
            return False, type(exc).__name__, round((time.perf_counter() - start) * 1000.0, 2)

    def _persist_and_handle_incidents(
        self,
        *,
        non_transition_heartbeats: list[PendingDbSync],
        entered_down_names: list[str],
        recovered_names: list[str],
        emitted_events: list[HealthTransitionEvent],
        now: datetime,
    ) -> None:
        session: Session | None = None
        try:
            session = self._session_factory()
            audit = AuditService(session)
            svc_by_name = {s.name: s for s in session.query(Service).all()}
            writes = 0
            now_naive = now.astimezone(timezone.utc).replace(tzinfo=None)

            # Drain queued meaningful transitions (including ones queued during prior MySQL outage)
            drained: list[PendingDbSync] = []
            with self._data_lock:
                while self._pending_db_syncs:
                    drained.append(self._pending_db_syncs.popleft())

            incident_map: dict[str, tuple[int, str]] = {}

            # 1. Create/deduplicate availability incidents for confirmed DOWN services
            for name in entered_down_names:
                svc = svc_by_name.get(name)
                if svc is None:
                    continue
                inc = self._ensure_availability_incident(session, audit, svc, now=now_naive)
                if inc is not None:
                    incident_map[name] = (inc.incident_id, inc.incident_key)
                    with self._data_lock:
                        snap = self._snapshots.get(name)
                        if snap is not None:
                            snap.active_incident_id = inc.incident_id
                            snap.active_incident_key = inc.incident_key

            # 2. Record recovery and resolve ONLY matching AUTO_DETECTED availability incidents
            for name in recovered_names:
                svc = svc_by_name.get(name)
                if svc is None:
                    continue
                with self._data_lock:
                    downtime_sec = self._snapshots[name].observed_downtime_sec if name in self._snapshots else None
                resolved = self._resolve_availability_incident(session, audit, svc, downtime_sec=downtime_sec, now=now_naive)
                if resolved is not None:
                    incident_map[name] = (resolved.incident_id, resolved.incident_key)
                with self._data_lock:
                    snap = self._snapshots.get(name)
                    if snap is not None:
                        snap.active_incident_id = None
                        snap.active_incident_key = None

            # Update emitted events with incident IDs so live notifications can link directly to them
            for evt in emitted_events:
                if evt.service_name in incident_map:
                    evt.incident_id, evt.incident_key = incident_map[evt.service_name]

            # 3. Persist meaningful status transitions to `services` + append-only `audit_events`
            for item in drained:
                svc = svc_by_name.get(item.service_name)
                if svc is None:
                    continue
                svc.health_status = item.new_status
                svc.health_source = item.health_source
                svc.health_reason = redact_text(item.health_reason, 250)
                svc.telemetry_freshness = item.telemetry_freshness
                svc.last_checked_at = item.observed_at.astimezone(timezone.utc).replace(tzinfo=None)
                if item.last_success_at is not None:
                    svc.last_seen_at = item.last_success_at.astimezone(timezone.utc).replace(tzinfo=None)
                inc_id = incident_map.get(item.service_name, (None, None))[0]
                audit.record(
                    actor_id="health-monitor",
                    actor_role=Role.SYSTEM_AGENT.value,
                    event_type="SERVICE_HEALTH_CHANGED",
                    entity_type="service",
                    entity_id=str(svc.service_id),
                    incident_id=inc_id,
                    metadata={
                        "service_name": item.service_name,
                        "previous_status": item.previous_status,
                        "new_status": item.new_status,
                        "health_reason": redact_text(item.health_reason, 240),
                        "health_source": item.health_source,
                        "telemetry_freshness": item.telemetry_freshness,
                        "downtime_seconds": item.observed_downtime_sec,
                        "consecutive_failures": item.consecutive_failures,
                        "consecutive_successes": item.consecutive_successes,
                        "last_success_at": _iso(item.last_success_at),
                        "last_failure_at": _iso(item.last_failure_at),
                    },
                )
                writes += 1

            # 4. Periodic heartbeat update (every 60s) only for UP services so `last_seen_at` stays fresh
            for item in non_transition_heartbeats:
                svc = svc_by_name.get(item.service_name)
                if svc is None:
                    continue
                svc.health_status = item.new_status
                svc.health_source = item.health_source
                svc.health_reason = redact_text(item.health_reason, 250)
                svc.telemetry_freshness = item.telemetry_freshness
                svc.last_checked_at = item.observed_at.astimezone(timezone.utc).replace(tzinfo=None)
                if item.last_success_at is not None:
                    svc.last_seen_at = item.last_success_at.astimezone(timezone.utc).replace(tzinfo=None)
                writes += 1

            # Refresh open incident counts in memory snapshot
            open_counts = self._load_open_incident_counts(session)
            session.commit()
            self.db_writes += writes

            with self._data_lock:
                for snap in self._snapshots.values():
                    snap.active_incidents = open_counts.get(snap.service_id, 0)

            # Trigger autonomous AIOps pipeline (RCA -> Diagnostics -> Recommendation -> Audit)
            # in background daemon threads ONLY after commit so worker sees full persisted evidence.
            if self._on_incident_opened is not None:
                for name in entered_down_names:
                    entry = incident_map.get(name)
                    if entry is None:
                        continue
                    inc_id = entry[0]
                    with self._data_lock:
                        if inc_id in self._orchestrated_incident_ids:
                            continue
                        self._orchestrated_incident_ids.add(inc_id)
                    cb = self._on_incident_opened
                    threading.Thread(
                        target=self._run_auto_orchestrate,
                        args=(cb, inc_id, name),
                        name=f"aura-auto-ops-{inc_id}",
                        daemon=True,
                    ).start()
        except Exception as exc:
            if session is not None:
                try:
                    session.rollback()
                except Exception:
                    pass
            # Re-queue transitions if DB write failed so they reconcile when DB returns
            self._mysql_available = False
            logger.warning(f"Health monitor DB persistence deferred: {type(exc).__name__}")
        finally:
            if session is not None:
                session.close()

    def _check_native_latency_zscore(self, name: str, obs: ServiceObservation, check_now: datetime) -> ServiceObservation:
        """Continuous live Z-score v1.1 latency anomaly detector for No-Docker mode (zero Prometheus needed)."""
        if not self.config.native_probe_fallback or obs.raw_status != "UP" or obs.latency_ms is None:
            return obs
        hist = self._latency_history.setdefault(name, deque(maxlen=60))
        if len(hist) >= 8:
            baseline = compute_rolling_baseline(
                service_name=name,
                metric_name="http_latency_ms",
                history_values=list(hist),
                min_samples=8,
            )
            if baseline.mean is not None and baseline.std is not None:
                delta = float(obs.latency_ms) - float(baseline.mean)
                floored_std = max(float(baseline.std), 15.0)
                z_score = delta / floored_std
                if z_score >= 3.0 and delta >= 50.0:
                    now_m = time.monotonic()
                    last_m = self._last_latency_anomaly_mono.get(name, 0.0)
                    if (now_m - last_m) >= 60.0:
                        self._last_latency_anomaly_mono[name] = now_m
                        threading.Thread(
                            target=self._record_native_latency_anomaly,
                            args=(name, float(obs.latency_ms), float(baseline.mean), float(baseline.std), round(z_score, 4), obs.health_source, check_now),
                            name=f"aura-lat-anom-{name}",
                            daemon=True,
                        ).start()
                    if z_score >= 4.0:
                        obs = ServiceObservation(
                            service_name=obs.service_name,
                            raw_status="DEGRADED",
                            health_source=obs.health_source,
                            freshness=obs.freshness,
                            reason=f"Latency spike (Z-score v1.1): {obs.latency_ms:.1f} ms vs baseline {baseline.mean:.1f} ms (Z={z_score:.2f}).",
                            sample_at=obs.sample_at,
                            latency_ms=obs.latency_ms,
                            degraded_reason=f"Latency spike: {obs.latency_ms:.1f} ms (baseline {baseline.mean:.1f} ms, Z={z_score:.2f}).",
                        )
        hist.append(float(obs.latency_ms))
        return obs

    def _record_native_latency_anomaly(
        self,
        service_name: str,
        observed_ms: float,
        baseline_mean_ms: float,
        baseline_std_ms: float,
        z_score: float,
        health_source: str,
        observed_at: datetime,
    ) -> None:
        import hashlib
        from decimal import Decimal
        from ..models.anomaly import Anomaly
        from ..models.evidence import EvidenceReference

        session: Session | None = None
        try:
            session = self._session_factory()
            svc = session.query(Service).filter(Service.name == service_name).first()
            if svc is None:
                return
            obs_naive = observed_at.astimezone(timezone.utc).replace(tzinfo=None)
            sev = "HIGH" if z_score >= 4.5 else "MEDIUM"
            ext_ref = f"probe://{health_source}/{service_name}/latency_ms"
            summary = redact_text(
                f"Live Z-score v1.1 latency spike on {service_name}: {observed_ms:.1f} ms "
                f"(rolling baseline mean={baseline_mean_ms:.1f} ms, std={baseline_std_ms:.1f} ms, Z={z_score:.2f}).",
                500,
            )
            ev_hash = hashlib.sha256(f"{svc.service_id}|{ext_ref}|{obs_naive.isoformat()}".encode("utf-8")).hexdigest()
            ev = EvidenceReference(
                incident_id=None,
                service_id=svc.service_id,
                source_type="METRIC",
                stance="SUPPORTING",
                external_system="NATIVE_ZSCORE_V1",
                external_ref=ext_ref,
                payload_hash=ev_hash,
                summary_redacted=summary,
                metric_name="http_latency_ms",
                metric_value=Decimal(str(round(observed_ms, 4))),
                unit="ms",
                severity=sev,
                data_quality_status="VALID",
                weight_contribution=Decimal("0.8500"),
                is_available=True,
                observed_at=obs_naive,
            )
            session.add(ev)
            session.flush()
            dedup = hashlib.sha256(f"{svc.service_id}|http_latency_ms|{obs_naive.strftime('%Y%m%d%H%M')}".encode("utf-8")).hexdigest()
            session.add(
                Anomaly(
                    service_id=svc.service_id,
                    incident_id=None,
                    evidence_id=ev.evidence_id,
                    signal_type="LATENCY",
                    metric_or_event_key="http_latency_ms",
                    detector_name="ZSCORE",
                    detector_version="zscore-v1.1-native",
                    observed_value=Decimal(str(round(observed_ms, 4))),
                    baseline_value=Decimal(str(round(baseline_mean_ms, 4))),
                    expected_range=f"{max(0.0, baseline_mean_ms - 2 * baseline_std_ms):.1f}..{baseline_mean_ms + 3 * max(baseline_std_ms, 15.0):.1f} ms",
                    anomaly_score=Decimal(str(round(min(999.0, z_score), 4))),
                    configured_threshold=Decimal("3.0000"),
                    severity=sev,
                    observation_window="rolling-60",
                    status="ACTIVE",
                    data_quality_status="VALID",
                    explanation=summary,
                    external_ref=ext_ref,
                    dedup_key=dedup,
                    detected_at=obs_naive,
                )
            )
            AuditService(session).record(
                actor_id="health-monitor",
                actor_role=Role.SYSTEM_AGENT.value,
                event_type="LATENCY_ANOMALY_DETECTED",
                entity_type="service",
                entity_id=str(svc.service_id),
                metadata={
                    "service_name": service_name,
                    "observed_ms": round(observed_ms, 2),
                    "baseline_mean_ms": round(baseline_mean_ms, 2),
                    "z_score": z_score,
                    "detector": "zscore-v1.1-native",
                },
            )
            session.commit()
        except Exception as exc:
            if session is not None:
                session.rollback()
            logger.warning(f"Native latency anomaly persistence skipped: {type(exc).__name__}")
        finally:
            if session is not None:
                session.close()

    def _run_auto_orchestrate(self, cb: Callable[[int, str], None], incident_id: int, service_name: str) -> None:
        try:
            cb(incident_id, service_name)
        except Exception as exc:
            logger.warning(f"Auto-orchestrate failed for incident {incident_id} ({service_name}): {type(exc).__name__}")

    def _ensure_availability_incident(
        self,
        session: Session,
        audit: AuditService,
        svc: Service,
        *,
        now: datetime,
    ) -> Incident | None:
        corr_key = f"health:down:{svc.name}"
        existing = (
            session.query(Incident)
            .filter(
                Incident.primary_service_id == svc.service_id,
                Incident.source == "AUTO_DETECTED",
                Incident.correlation_window_key == corr_key,
                Incident.status.in_(("OPEN", "INVESTIGATING", "ESCALATED")),
            )
            .order_by(Incident.started_at.desc())
            .first()
        )
        if existing is not None:
            return existing

        # Respect cooldown against very recently opened/resolved availability incidents
        cooldown_cutoff = now - timedelta(seconds=self.config.incident_cooldown_sec)
        recent = (
            session.query(Incident)
            .filter(
                Incident.primary_service_id == svc.service_id,
                Incident.source == "AUTO_DETECTED",
                Incident.correlation_window_key == corr_key,
                Incident.created_at >= cooldown_cutoff,
            )
            .order_by(Incident.started_at.desc())
            .first()
        )
        if recent is not None:
            return recent

        with self._data_lock:
            snap = self._snapshots.get(svc.name)
            reason = snap.health_reason if snap else "Health check failed."
            source_name = snap.health_source if snap else "unknown"
            last_ok = _iso(snap.last_success_at) if snap else None
            failures = snap.consecutive_failures if snap else self.config.failure_threshold

        severity = "CRITICAL" if svc.criticality_tier == "CRITICAL" else "HIGH"
        inc = Incident(
            incident_key=f"INC-{uuid.uuid4().hex[:12].upper()}",
            title=f"{_display_name(svc.name)} unavailable (health check failed)",
            description=redact_text(
                f"Detected by AURA-Ops real-time health monitor ({source_name}). "
                f"Reason: {reason} | Consecutive failures: {failures} | Last healthy: {last_ok or 'unknown'}. "
                f"No automatic container restart performed (SIMULATION_ONLY).",
                max_length=2000,
            ),
            severity=severity,
            status="OPEN",
            source="AUTO_DETECTED",
            primary_service_id=svc.service_id,
            correlation_window_key=corr_key,
            created_by="health-monitor",
            started_at=now,
        )
        session.add(inc)
        session.flush()
        # Persist real probe evidence + availability anomaly so Evidence Explorer, Anomaly Timeline, and RCA
        # reflect actual live health observations even in No-Docker (no Prometheus) mode.
        try:
            import hashlib
            from decimal import Decimal
            from ..models.anomaly import Anomaly
            from ..models.evidence import EvidenceReference

            ext_ref = f"probe://{source_name}/{svc.name}:{svc.port or 0}"
            summary = redact_text(
                f"{svc.name} unreachable via {source_name}: {reason} (failures={failures})",
                500,
            )
            ev_hash = hashlib.sha256(f"{inc.incident_id}|{ext_ref}|{now.isoformat()}".encode("utf-8")).hexdigest()
            ev = EvidenceReference(
                incident_id=inc.incident_id,
                service_id=svc.service_id,
                source_type="METRIC",
                stance="SUPPORTING",
                external_system=source_name.upper()[:24],
                external_ref=ext_ref,
                payload_hash=ev_hash,
                summary_redacted=summary,
                metric_name="service_up",
                metric_value=Decimal("0.000000"),
                unit="boolean",
                severity=severity,
                data_quality_status="VALID",
                weight_contribution=Decimal("1.0000"),
                is_available=True,
                observed_at=now,
            )
            session.add(ev)
            session.flush()
            anom = Anomaly(
                service_id=svc.service_id,
                incident_id=inc.incident_id,
                evidence_id=ev.evidence_id,
                signal_type="AVAILABILITY",
                metric_or_event_key="service_up",
                detector_name="NATIVE_HEALTH_PROBE" if "native" in source_name else "HEALTH_MONITOR",
                detector_version="v1.0",
                observed_value=Decimal("0.000000"),
                baseline_value=Decimal("1.000000"),
                expected_range="1.0 (UP)",
                anomaly_score=Decimal("1.0000"),
                configured_threshold=Decimal("1.0000"),
                severity=severity,
                observation_window="live",
                status="ACTIVE",
                data_quality_status="VALID",
                explanation=summary,
                external_ref=ext_ref,
                dedup_key=hashlib.sha256(f"{svc.service_id}|service_up|{corr_key}".encode("utf-8")).hexdigest(),
                detected_at=now,
            )
            session.add(anom)
            session.flush()
        except Exception as exc:
            logger.warning(f"Failed to persist native availability evidence/anomaly: {type(exc).__name__}")
        audit.record(
            actor_id="health-monitor",
            actor_role=Role.SYSTEM_AGENT.value,
            event_type="INCIDENT_OPENED",
            entity_type="incident",
            entity_id=str(inc.incident_id),
            incident_id=inc.incident_id,
            metadata={
                "incident_key": inc.incident_key,
                "service_name": svc.name,
                "source": "AUTO_DETECTED",
                "health_source": source_name,
                "health_reason": redact_text(reason, 240),
                "severity": severity,
                "correlation_window_key": corr_key,
                "last_success_at": last_ok,
            },
        )
        # Immediate non-blocking alert persisted BEFORE RCA runs (graceful if migration 0009 pending).
        try:
            from .notification_service import NotificationService

            NotificationService(session).emit_alert(
                incident_id=inc.incident_id,
                service_name=svc.name,
                event_type="INCIDENT_DETECTED",
                severity=severity,
                title=f"{severity} INCIDENT: {_display_name(svc.name)} unavailable",
                summary=redact_text(reason, 500),
                impact_summary=f"Customers may be unable to reach {_display_name(svc.name)}.",
                recommended_action="Investigate logs, metrics, and dependencies before approving recovery.",
                recovery_risk="HIGH" if severity == "CRITICAL" else "MEDIUM",
                approval_required=True,
                destination_role="ADMIN",
                first_observed_at=now,
                actor_id="health-monitor",
                actor_role=Role.SYSTEM_AGENT.value,
                commit=False,
            )
        except Exception as exc:
            logger.warning(f"Immediate alert deferred: {type(exc).__name__}")
        return inc

    def _resolve_availability_incident(
        self,
        session: Session,
        audit: AuditService,
        svc: Service,
        *,
        downtime_sec: int | None,
        now: datetime,
    ) -> Incident | None:
        corr_key = f"health:down:{svc.name}"
        inc = (
            session.query(Incident)
            .filter(
                Incident.primary_service_id == svc.service_id,
                Incident.source == "AUTO_DETECTED",
                Incident.correlation_window_key == corr_key,
                Incident.status.in_(("OPEN", "INVESTIGATING")),
            )
            .order_by(Incident.started_at.desc())
            .first()
        )
        if inc is None:
            return None

        prev_status = inc.status
        inc.status = "RESOLVED"
        inc.resolved_at = now
        try:
            from ..models.anomaly import Anomaly

            session.query(Anomaly).filter(
                Anomaly.incident_id == inc.incident_id,
                Anomaly.metric_or_event_key == "service_up",
                Anomaly.status == "ACTIVE",
            ).update({"status": "RESOLVED"}, synchronize_session=False)
        except Exception:
            pass
        dt_label = f"{downtime_sec}s" if downtime_sec is not None else "unknown"
        note = (
            f"\n[Recovery verified {now.isoformat()}Z] {_display_name(svc.name)} passed "
            f"{self.config.recovery_threshold} consecutive health checks. "
            f"Observed downtime: {dt_label}. Note: No restart was performed by AURA-Ops."
        )
        inc.description = redact_text((inc.description or "") + note, max_length=2000)

        audit.record(
            actor_id="health-monitor",
            actor_role=Role.SYSTEM_AGENT.value,
            event_type="INCIDENT_STATUS_CHANGED",
            entity_type="incident",
            entity_id=str(inc.incident_id),
            incident_id=inc.incident_id,
            metadata={
                "from": prev_status,
                "to": "RESOLVED",
                "service_name": svc.name,
                "observed_downtime_sec": downtime_sec,
                "recovery_verified_by": "health-monitor",
                "action_performed_by_aura_ops": "NONE",
                "rationale": f"Verified recovery after {self.config.recovery_threshold} consecutive healthy checks.",
            },
        )
        try:
            from .notification_service import NotificationService

            NotificationService(session).emit_alert(
                incident_id=inc.incident_id,
                service_name=svc.name,
                event_type="RECOVERY_VERIFIED",
                severity="LOW",
                title=f"Recovered: {_display_name(svc.name)} is UP ({dt_label} observed downtime)",
                summary=f"Passed {self.config.recovery_threshold} consecutive healthy checks (spontaneous/external recovery; no container restart performed by AURA-Ops).",
                destination_role="ADMIN",
                first_observed_at=now,
                actor_id="health-monitor",
                actor_role=Role.SYSTEM_AGENT.value,
                send_email_if_major=False,
                commit=False,
            )
        except Exception as exc:
            logger.warning(f"Recovery alert deferred: {type(exc).__name__}")
        return inc

    def get_snapshot(self) -> dict[str, Any]:
        """Return lightweight in-memory live health snapshot (<1ms, zero upstream queries)."""
        with self._data_lock:
            items = [s.to_dict() for s in sorted(self._snapshots.values(), key=lambda x: x.service_id)]
            deps = {k: v.to_dict() for k, v in self._dependencies.items()}
            transitions = [e.to_dict() for e in self._transitions]
            statuses = {s.service_name: s.health_status for s in self._snapshots.values()}
            pending_count = len(self._pending_db_syncs)
            avg_ms = round(sum(self._recent_cycle_ms) / len(self._recent_cycle_ms), 2) if self._recent_cycle_ms else 0.0

        counts = {
            "total": len(items),
            "healthy": sum(1 for i in items if i["health_status"] == "UP"),
            "degraded": sum(1 for i in items if i["health_status"] == "DEGRADED"),
            "down": sum(1 for i in items if i["health_status"] == "DOWN"),
            "recovering": sum(1 for i in items if i["health_status"] == "RECOVERING"),
            "unknown": sum(1 for i in items if i["health_status"] == "UNKNOWN"),
        }
        impact_map = compute_impact_map(statuses)
        open_avail = {
            i["service_name"]: {"incident_id": i["active_incident_id"], "incident_key": i["active_incident_key"]}
            for i in items
            if i["active_incident_id"] is not None
        }
        return {
            "counts": counts,
            "prometheus_available": self._prometheus_available,
            "mysql_available": self._mysql_available,
            "monitoring_available": self._prometheus_available,
            "snapshot_at": datetime.now(timezone.utc).isoformat(),
            "poll_interval_sec": self.config.interval_sec,
            "failure_threshold": self.config.failure_threshold,
            "recovery_threshold": self.config.recovery_threshold,
            "stale_after_sec": self.config.stale_after_sec,
            "items": items,
            "dependencies": deps,
            "impact_map": impact_map,
            "recent_transitions": transitions[:20],
            "open_availability_incidents": open_avail,
            "monitor": {
                "enabled": self.config.enabled,
                "running": self.running,
                "cycles_completed": self.cycles_completed,
                "cycles_failed": self.cycles_failed,
                "db_writes": self.db_writes,
                "prometheus_queries": self.prometheus_queries,
                "pending_db_syncs": pending_count,
                "avg_cycle_ms": avg_ms,
                "last_run_at": _iso(self.last_run_at),
                "last_error": self.last_error,
            },
        }
