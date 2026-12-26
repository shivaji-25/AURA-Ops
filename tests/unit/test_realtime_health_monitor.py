from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters.http_base import AdapterUnavailableError
from backend.app.adapters.prometheus import PrometheusTargetSnapshot
from backend.app.api.deps import get_health_monitor
from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database.base import Base
from backend.app.main import create_app
from backend.app.models.audit import AuditEvent
from backend.app.models.incident import Incident
from backend.app.models.service import Service
from backend.app.services.realtime_health_monitor import (
    HealthMonitorConfig,
    RealtimeHealthMonitor,
    ServiceHealthSnapshot,
    ServiceObservation,
    apply_health_observation,
    compute_impact_map,
)
from backend.app.services.service_registry import VERIFIED_CINEBOOK_SERVICES

ALL_PROM_SERVICES = [
    "api-gateway",
    "auth-service",
    "catalog-service",
    "booking-service",
    "payment-service",
    "notification-service",
    "admin-service",
]


class FakePrometheus:
    def __init__(self) -> None:
        self.available = True
        self.targets: dict[str, PrometheusTargetSnapshot] = {}
        self.call_count = 0

    def set_all_up(self, ts: datetime) -> None:
        self.available = True
        self.targets = {
            name: PrometheusTargetSnapshot(
                service=name,
                health="UP",
                last_scrape_at=ts,
                last_scrape_duration_ms=12.0,
                scrape_interval_sec=3.0,
                last_error=None,
                scrape_url=f"http://{name}:9091/actuator/prometheus",
            )
            for name in ALL_PROM_SERVICES
        }

    def set_target(self, name: str, health: str, ts: datetime, err: str | None = None) -> None:
        self.targets[name] = PrometheusTargetSnapshot(
            service=name,
            health=health,
            last_scrape_at=ts,
            last_scrape_duration_ms=15.0,
            scrape_interval_sec=3.0,
            last_error=err,
            scrape_url=f"http://{name}:9091/actuator/prometheus",
        )

    def get_targets_details(self) -> dict[str, PrometheusTargetSnapshot]:
        self.call_count += 1
        if not self.available:
            raise AdapterUnavailableError("Prometheus unreachable")
        return dict(self.targets)


def _make_sqlite_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    s = factory()
    for spec in VERIFIED_CINEBOOK_SERVICES:
        s.add(
            Service(
                name=spec["name"],
                service_type=spec["service_type"],
                port=spec["port"],
                gateway_route=spec.get("gateway_route"),
                is_internal_only=spec.get("is_internal_only", False),
                criticality_tier=spec.get("criticality_tier", "MEDIUM"),
                dependency_names=spec.get("dependency_names", []),
                telemetry_sources=spec.get("telemetry_sources", {}),
                health_status="UNKNOWN",
            )
        )
    s.commit()
    s.close()
    return factory


def _make_monitor(
    session_factory,
    fake_prom: FakePrometheus,
    *,
    mysql_ok_ref: list[bool] | None = None,
    frontend_ok_ref: list[bool] | None = None,
    failure_threshold: int = 2,
    recovery_threshold: int = 2,
    stale_after_sec: float = 15.0,
) -> RealtimeHealthMonitor:
    mysql_state = mysql_ok_ref if mysql_ok_ref is not None else [True]
    fe_state = frontend_ok_ref if frontend_ok_ref is not None else [True]

    def mysql_ping() -> tuple[bool, str | None]:
        return (True, None) if mysql_state[0] else (False, "ConnectionRefused")

    def http_probe(url: str, timeout: float) -> tuple[bool, float | None, str | None]:
        if "localhost:80" in url:
            return (True, 5.0, None) if fe_state[0] else (False, 5.0, "ConnectError")
        return True, 4.0, None

    mon = RealtimeHealthMonitor(
        config=HealthMonitorConfig(
            enabled=True,
            interval_sec=3.0,
            timeout_sec=2.0,
            failure_threshold=failure_threshold,
            recovery_threshold=recovery_threshold,
            max_concurrency=4,
            stale_after_sec=stale_after_sec,
            dependency_check_interval_sec=9.0,
            incident_cooldown_sec=0,
        ),
        session_factory=session_factory,
        prometheus=fake_prom,  # type: ignore[arg-type]
        mysql_ping_fn=mysql_ping,
        http_probe_fn=http_probe,
    )
    mon.hydrate_from_db()
    return mon


def test_all_services_healthy_and_snapshot_fields():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom)

    res = mon.run_cycle(now=t0)
    assert res["prometheus_available"] is True
    assert res["mysql_available"] is True

    snap = mon.get_snapshot()
    assert snap["counts"]["total"] == 9
    assert snap["counts"]["healthy"] == 9
    assert snap["counts"]["down"] == 0
    assert snap["impact_map"] == {}
    assert set(snap["dependencies"].keys()) >= {"backend", "mysql", "prometheus", "grafana", "loki", "tempo", "alloy", "otel-collector"}

    by_name = {i["service_name"]: i for i in snap["items"]}
    required_fields = {
        "service_id", "service_name", "health_status", "health_reason",
        "last_checked_at", "last_success_at", "last_failure_at",
        "health_source", "consecutive_failures", "consecutive_successes",
        "telemetry_freshness",
    }
    assert required_fields <= set(by_name["api-gateway"].keys())
    assert by_name["mysql-db"]["health_source"] == "mysql_ping"
    assert by_name["frontend"]["health_source"] == "http_probe"
    assert snap["dependencies"]["otel-collector"]["status"] == "UNKNOWN"


def test_transient_failure_no_down_no_incident_then_two_consecutive_failures():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom)
    mon.run_cycle(now=t0)

    # 1st failed scrape -> still UP, consecutive_failures == 1, NO incident!
    t1 = t0 + timedelta(seconds=3)
    prom.set_target("api-gateway", "DOWN", t1, err="connection refused")
    mon.run_cycle(now=t1)
    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["api-gateway"]["health_status"] == "UP"
    assert by_name["api-gateway"]["consecutive_failures"] == 1
    assert "Transient failure" in by_name["api-gateway"]["health_reason"]

    # Same scrape sample timestamp repeated -> MUST NOT count twice!
    mon.run_cycle(now=t1 + timedelta(seconds=1))
    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["api-gateway"]["health_status"] == "UP"
    assert by_name["api-gateway"]["consecutive_failures"] == 1

    # 2nd distinct failed scrape -> confirmed DOWN + 1 AUTO_DETECTED incident!
    t2 = t0 + timedelta(seconds=6)
    prom.set_target("api-gateway", "DOWN", t2, err="connection refused")
    res = mon.run_cycle(now=t2)
    assert res["entered_down"] == ["api-gateway"]

    snap = mon.get_snapshot()
    by_name = {i["service_name"]: i for i in snap["items"]}
    assert by_name["api-gateway"]["health_status"] == "DOWN"
    assert by_name["api-gateway"]["consecutive_failures"] == 2
    assert by_name["api-gateway"]["active_incident_id"] is not None
    # Impact map flags frontend as POTENTIAL_IMPACT, NOT DOWN
    assert by_name["frontend"]["health_status"] == "UP"
    assert snap["impact_map"]["frontend"]["impact_level"] == "POTENTIAL_IMPACT"
    assert "booking-service" not in snap["impact_map"]

    # Repeated polling while still DOWN -> zero duplicate incidents!
    t3 = t0 + timedelta(seconds=9)
    prom.set_target("api-gateway", "DOWN", t3, err="connection refused")
    mon.run_cycle(now=t3)
    s = factory()
    try:
        incs = s.query(Incident).filter(Incident.source == "AUTO_DETECTED").all()
        assert len(incs) == 1
        assert incs[0].severity == "CRITICAL"
        assert incs[0].correlation_window_key == "health:down:api-gateway"
        svc_row = s.query(Service).filter(Service.name == "api-gateway").one()
        assert svc_row.health_status == "DOWN"
    finally:
        s.close()


def test_booking_and_payment_failures_and_recovery_with_unrelated_incident():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom)
    mon.run_cycle(now=t0)

    # Seed an unrelated manual incident on booking-service that MUST stay OPEN on recovery
    s = factory()
    booking_id = s.query(Service).filter(Service.name == "booking-service").one().service_id
    manual_inc = Incident(
        incident_key="INC-MANUAL001",
        title="Manual booking check",
        severity="LOW",
        status="OPEN",
        source="MANUAL_TEST",
        primary_service_id=booking_id,
    )
    s.add(manual_inc)
    s.commit()
    s.close()

    # Fail both booking-service and payment-service across 2 distinct scrapes
    for i in (1, 2):
        ti = t0 + timedelta(seconds=3 * i)
        prom.set_target("booking-service", "DOWN", ti, err="dial tcp refused")
        prom.set_target("payment-service", "DOWN", ti, err="context deadline exceeded")
        mon.run_cycle(now=ti)

    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["booking-service"]["health_status"] == "DOWN"
    assert by_name["payment-service"]["health_status"] == "DOWN"

    # First healthy scrape -> RECOVERING (not yet UP)
    t3 = t0 + timedelta(seconds=12)
    prom.set_target("booking-service", "UP", t3)
    mon.run_cycle(now=t3)
    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["booking-service"]["health_status"] == "RECOVERING"
    assert by_name["booking-service"]["consecutive_successes"] == 1

    # Second healthy scrape -> confirmed UP, observed downtime computed, auto-incident RESOLVED
    t4 = t0 + timedelta(seconds=15)
    prom.set_target("booking-service", "UP", t4)
    res = mon.run_cycle(now=t4)
    assert res["recovered"] == ["booking-service"]
    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["booking-service"]["health_status"] == "UP"
    assert by_name["booking-service"]["observed_downtime_sec"] == 9  # t4 (15s) - t2 (6s)

    s = factory()
    try:
        auto_booking = s.query(Incident).filter(Incident.correlation_window_key == "health:down:booking-service").one()
        assert auto_booking.status == "RESOLVED"
        assert auto_booking.resolved_at is not None
        # Manual incident MUST remain untouched
        manual_after = s.query(Incident).filter(Incident.incident_key == "INC-MANUAL001").one()
        assert manual_after.status == "OPEN"
        # Audit trail captures both transition & action_performed_by_aura_ops=NONE
        audits = s.query(AuditEvent).filter(AuditEvent.event_type == "SERVICE_HEALTH_CHANGED").all()
        assert len(audits) >= 3
    finally:
        s.close()


def test_slow_degraded_service_state_machine():
    snap = ServiceHealthSnapshot(
        service_id=4, service_name="booking-service", service_type="MICROSERVICE",
        port=8083, gateway_route="/api/bookings/**", is_internal_only=False, criticality_tier="CRITICAL",
        health_status="UP",
    )
    now = datetime.now(timezone.utc)
    obs = ServiceObservation(
        service_name="booking-service",
        raw_status="DEGRADED",
        health_source="prometheus_target",
        freshness="FRESH",
        reason="UP",
        degraded_reason="P95 latency 2100.0 ms >= 1500.0 ms",
        sample_at=now,
    )
    changed, entered_down, recovered = apply_health_observation(snap, obs, now=now)
    assert changed is True and entered_down is False and recovered is False
    assert snap.health_status == "DEGRADED"
    assert "2100" in snap.health_reason


def test_prometheus_unavailable_marks_unknown_not_down():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom)
    mon.run_cycle(now=t0)

    prom.available = False
    t1 = t0 + timedelta(seconds=3)
    mon.run_cycle(now=t1)

    snap = mon.get_snapshot()
    assert snap["prometheus_available"] is False
    assert snap["dependencies"]["prometheus"]["status"] == "DOWN"
    by_name = {i["service_name"]: i for i in snap["items"]}
    # Prometheus-backed services MUST be UNKNOWN/UNAVAILABLE (never DOWN!)
    for svc in ALL_PROM_SERVICES:
        assert by_name[svc]["health_status"] == "UNKNOWN"
        assert by_name[svc]["telemetry_freshness"] == "UNAVAILABLE"
    # Direct probes stay honest and independent of Prometheus
    assert by_name["mysql-db"]["health_status"] == "UP"
    assert by_name["frontend"]["health_status"] == "UP"


def test_stale_telemetry_and_missing_scrape_target():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom, stale_after_sec=15.0)
    mon.run_cycle(now=t0)

    # Remove notification-service from targets & make auth-service sample 30s old
    prom.targets.pop("notification-service")
    prom.set_target("auth-service", "UP", t0 - timedelta(seconds=30))
    mon.run_cycle(now=t0 + timedelta(seconds=3))

    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["notification-service"]["health_status"] == "UNKNOWN"
    assert by_name["notification-service"]["telemetry_freshness"] == "MISSING"
    assert by_name["auth-service"]["health_status"] == "UNKNOWN"
    assert by_name["auth-service"]["telemetry_freshness"] == "STALE"


def test_database_unavailable_graceful_and_reconciles_on_restore():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    mysql_ok = [True]
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom, mysql_ok_ref=mysql_ok)
    mon.run_cycle(now=t0)

    # Simulate MySQL outage while catalog-service also fails twice
    mysql_ok[0] = False
    for i in (1, 2):
        ti = t0 + timedelta(seconds=3 * i)
        prom.set_target("catalog-service", "DOWN", ti, err="refused")
        mon.run_cycle(now=ti)

    snap = mon.get_snapshot()
    assert snap["mysql_available"] is False
    assert snap["dependencies"]["mysql"]["status"] == "DOWN"
    assert snap["monitor"]["pending_db_syncs"] >= 1
    by_name = {i["service_name"]: i for i in snap["items"]}
    assert by_name["catalog-service"]["health_status"] == "DOWN"

    # Restore MySQL -> pending transitions reconcile cleanly!
    mysql_ok[0] = True
    t3 = t0 + timedelta(seconds=9)
    prom.set_target("catalog-service", "DOWN", t3, err="refused")
    mon.run_cycle(now=t3)
    assert mon.get_snapshot()["monitor"]["pending_db_syncs"] == 0
    s = factory()
    try:
        assert s.query(Service).filter(Service.name == "catalog-service").one().health_status == "DOWN"
    finally:
        s.close()


def test_monitor_restart_rehydrates_and_concurrent_clients_share_snapshot():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon1 = _make_monitor(factory, prom)
    mon1.run_cycle(now=t0)
    prom.set_target("payment-service", "DOWN", t0 + timedelta(seconds=3), err="err")
    mon1.run_cycle(now=t0 + timedelta(seconds=3))
    prom.set_target("payment-service", "DOWN", t0 + timedelta(seconds=6), err="err")
    mon1.run_cycle(now=t0 + timedelta(seconds=6))

    # Simulate restart: new monitor hydrates DOWN from DB instead of fabricating UP
    mon2 = _make_monitor(factory, prom)
    assert {i["service_name"]: i["health_status"] for i in mon2.get_snapshot()["items"]}["payment-service"] == "DOWN"

    # 10 concurrent API clients reading /api/v1/services/health/live trigger ZERO extra Prometheus queries
    queries_before = prom.call_count
    app = create_app()
    cfg = get_settings()
    token = create_access_token("rt-viewer", Role.VIEWER, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=10)
    app.dependency_overrides[get_health_monitor] = lambda: mon2
    try:
        client = TestClient(app)
        assert client.get("/api/v1/services/health/live").status_code == 401
        results: list[int] = []
        threads = [
            threading.Thread(
                target=lambda: results.append(
                    client.get("/api/v1/services/health/live", headers={"Authorization": f"Bearer {token}"}).status_code
                )
            )
            for _ in range(10)
        ]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert results == [200] * 10
        assert prom.call_count == queries_before
    finally:
        app.dependency_overrides.clear()


def test_scheduler_overlap_prevention():
    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    mon = _make_monitor(factory, prom)
    overlap_detected = False
    active = 0
    lock = threading.Lock()

    def slow_cycle(*, now=None):
        nonlocal active, overlap_detected
        with lock:
            active += 1
            if active > 1:
                overlap_detected = True
        time.sleep(0.08)
        with lock:
            active -= 1
        return {}

    mon.run_cycle = slow_cycle  # type: ignore[method-assign]
    mon.config = HealthMonitorConfig(enabled=True, interval_sec=0.01)

    async def _run():
        await mon.start()
        await asyncio.sleep(0.15)
        await mon.stop()

    asyncio.run(_run())
    assert overlap_detected is False


def test_impact_map_distinguishes_confirmed_down_from_potential_impact():
    statuses = {s["name"]: "UP" for s in VERIFIED_CINEBOOK_SERVICES}
    statuses["api-gateway"] = "DOWN"
    imap = compute_impact_map(statuses)
    assert "api-gateway" not in imap
    assert imap["frontend"]["impact_level"] == "POTENTIAL_IMPACT"
    assert "payment-service" not in imap  # downstream, not caller
