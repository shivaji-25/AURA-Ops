"""Isolated unit tests for AURA-Ops Phase 6 RCA engine (synthetic fixtures clearly labeled)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters import LokiAdapter, ParsedTrace, PrometheusAdapter, SpanSummary, TempoAdapter
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.detection import QualityStatus
from backend.app.main import create_app
from backend.app.normalization import normalize_trace_summary
from backend.app.rca import (
    CandidateGenerator,
    EvidenceEvaluator,
    IncidentContext,
    LogEvidenceItem,
    MetricEvidenceItem,
    RankingEngine,
    ServiceDependencyGraph,
    analyze_parsed_trace,
    build_correlation_window,
    evaluate_rca_runs,
    merge_intervals,
)
from backend.app.services import ServiceRegistryService

TEST_SECRET = "phase6-unit-test-secret-minimum-32-chars-long"


def _sqlite_env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def test_dependency_graph_direction_cycles_and_traversal() -> None:
    g = ServiceDependencyGraph()
    snap = g.snapshot()
    assert snap["node_count"] == 9
    assert snap["edge_count"] == 18

    # Edge A -> B means A depends on B
    down_pay = g.downstream_dependencies("payment-service", max_hops=2)
    assert "booking-service" in down_pay
    assert "mysql-db" in down_pay

    up_mysql = g.upstream_dependents("mysql-db", max_hops=1)
    assert {"auth-service", "catalog-service", "booking-service", "payment-service", "admin-service"}.issubset(set(up_mysql.keys()))

    # Verified bidirectional cycle catalog-service <-> booking-service handled safely
    cycles = g.detect_cycles()
    assert any({"catalog-service", "booking-service"}.issubset(set(c)) for c in cycles)

    shared = g.shared_dependencies(["admin-service", "payment-service"], max_hops=2)
    assert "booking-service" in shared
    assert "mysql-db" in shared

    paths = g.propagation_paths("api-gateway", "mysql-db", max_hops=4)
    assert len(paths) >= 1


def test_temporal_window_online_blocks_future_leakage() -> None:
    anchor = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)
    now = anchor + timedelta(minutes=2)
    win_on = build_correlation_window(anchor, pre_minutes=10, incident_minutes=15, post_minutes=5, mode="ONLINE", now_utc=now)
    assert win_on.analysis_cutoff == now
    assert win_on.contains_online(anchor + timedelta(minutes=1)) is True
    assert win_on.contains_online(anchor + timedelta(minutes=10)) is False

    win_ret = build_correlation_window(anchor, pre_minutes=10, incident_minutes=15, post_minutes=5, mode="RETROSPECTIVE", now_utc=now)
    assert win_ret.contains_online(anchor + timedelta(minutes=10)) is True


def test_trace_parallel_intervals_and_actuator_filtering() -> None:
    # Overlapping intervals [0, 10] and [5, 15] must merge to 15, NOT 25!
    assert merge_intervals([(0.0, 10.0), (5.0, 15.0), (20.0, 25.0)]) == 20.0

    sig_act = normalize_trace_summary(
        service_name="api-gateway",
        trace_id="a" * 32,
        root_operation="GET /actuator/prometheus",
        duration_ms=5.0,
        participating_services=["api-gateway"],
        span_count=1,
        error_span_count=0,
        observed_at=datetime.now(timezone.utc),
        external_ref="tempo://act",
    )
    act_trace = ParsedTrace("a" * 32, "api-gateway", "GET /actuator/prometheus", 5.0, ["api-gateway"], [], 0, None, sig_act)
    assert analyze_parsed_trace(act_trace) is None

    spans = [
        SpanSummary("s1", None, "api-gateway", "GET /api/admin/dashboard", 500.0, False),
        SpanSummary("s2", "s1", "admin-service", "GET /api/admin/dashboard", 420.0, False),
        SpanSummary("s3", "s2", "booking-service", "SELECT cinebook_booking.booking", 310.0, True),
    ]
    sig_bus = normalize_trace_summary(
        service_name="api-gateway",
        trace_id="b" * 32,
        root_operation="GET /api/admin/dashboard",
        duration_ms=500.0,
        participating_services=["api-gateway", "admin-service", "booking-service"],
        span_count=3,
        error_span_count=1,
        observed_at=datetime.now(timezone.utc),
        external_ref="tempo://bus",
    )
    bus = analyze_parsed_trace(
        ParsedTrace("b" * 32, "api-gateway", "GET /api/admin/dashboard", 500.0, ["api-gateway", "admin-service", "booking-service"], spans, 1, None, sig_bus)
    )
    assert bus is not None
    assert bus.slowest_db_span_ms == 310.0
    assert bus.local_self_ms_by_service["api-gateway"] == 80.0
    assert ("api-gateway", "admin-service") in bus.edges_observed


def test_candidate_generation_ranking_missing_vs_contradicting_and_insufficient() -> None:
    g = ServiceDependencyGraph()
    ctx = IncidentContext(
        incident_id=99,
        incident_key="INC-SYNTH",
        title="Synthetic CPU & DB pool test",
        source="AUTO_DETECTED",
        status="OPEN",
        severity="HIGH",
        primary_service_name="booking-service",
        primary_service_id=4,
        affected_services=["booking-service"],
        started_at=datetime.now(timezone.utc),
    )
    cands = CandidateGenerator(g).generate(ctx, max_hops=1)
    assert any(c.candidate_code == "DB_POOL_EXHAUSTION:booking-service" for c in cands)
    assert any(c.cause_category == "UNKNOWN_CAUSE" for c in cands)

    # Scenario A: Zero available evidence -> INSUFFICIENT_EVIDENCE + UNKNOWN_CAUSE ranked #1
    ev_empty = EvidenceEvaluator().evaluate(
        context=ctx, candidates=cands, metrics=[], logs=[], traces=[], loki_unavailable_services=["booking-service"], tempo_available=False
    )
    st_empty, ranked_empty = RankingEngine().rank(ev_empty)
    assert st_empty == "INSUFFICIENT_EVIDENCE"
    assert ranked_empty[0].cause_category == "UNKNOWN_CAUSE"

    # Scenario B: Strong DB pool evidence + missing logs MUST NOT become contradicting
    now = datetime.now(timezone.utc)
    metrics = [
        MetricEvidenceItem("booking-service", "db_pool_utilization", "DB_POOL_SATURATION", 0.96, 0.2, "ratio", QualityStatus.VALID, True, "METRIC_RULE_DB_POOL", "pool 96%", "prom://1", now),
        MetricEvidenceItem("booking-service", "process_cpu_usage", "CPU_SATURATION", 0.12, 0.10, "ratio", QualityStatus.VALID, False, "METRIC_RULE_CPU", "cpu normal", "prom://2", now),
    ]
    logs = [
        LogEvidenceItem("booking-service", "DB_EXCEPTION", "LOG_RULE_DB_EXC", "ERROR", None, 4, "HikariPool connection timeout", "loki://1", now),
    ]
    bundles = EvidenceEvaluator().evaluate(
        context=ctx, candidates=cands, metrics=metrics, logs=logs, traces=[], loki_unavailable_services=[], tempo_available=True
    )
    st_ok, ranked_ok = RankingEngine().rank(bundles)
    assert st_ok == "COMPLETED"
    assert ranked_ok[0].candidate_code == "DB_POOL_EXHAUSTION:booking-service"
    assert ranked_ok[0].causal_status == "CORRELATED"
    assert ranked_ok[0].supporting_count == 2
    assert ranked_ok[0].contradicting_count == 0


def test_rca_evaluation_metrics_utility() -> None:
    # Unlabeled -> None for accuracy/MRR (never fabricates!)
    unlab = evaluate_rca_runs([(["CPU:svc"], None, 0.5, False)])
    assert unlab.top1_accuracy is None
    assert unlab.mrr is None

    lab = evaluate_rca_runs([
        (["A", "B", "C"], "A", 1.0, False),
        (["B", "A", "C"], "A", 0.5, False),
        (["UNKNOWN"], "Z", 0.0, True),
    ])
    assert lab.top1_accuracy == round(1 / 3, 4)
    assert lab.top3_accuracy == round(2 / 3, 4)
    assert lab.mrr == round((1.0 + 0.5 + 0.0) / 3, 4)
    assert lab.false_attribution_rate == round(1 / 3, 4)


def test_rca_api_persistence_versioning_and_rbac() -> None:
    SessionLocal = _sqlite_env()
    db = SessionLocal()
    ServiceRegistryService(db, prometheus=None).sync_registry(refresh_health=False)
    db.close()

    app = create_app()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="sqlite://",
        aura_jwt_secret=TEST_SECRET,
        auth_required=True,
        prometheus_url="http://127.0.0.1:19999",
        loki_url="http://127.0.0.1:19999",
        tempo_url="http://127.0.0.1:19999",
    )
    client = TestClient(app)

    tok_v = {"Authorization": f"Bearer {create_access_token('v', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_o = {"Authorization": f"Bearer {create_access_token('o', Role.OPERATOR, secret=TEST_SECRET)}"}

    # Create incident first
    r_inc = client.post("/api/v1/incidents", json={"title": "RCA unit test", "severity": "MEDIUM", "primary_service_id": 3, "source": "MANUAL_TEST"}, headers=tok_o)
    assert r_inc.status_code == 201
    inc_id = r_inc.json()["incident_id"]

    # Auth/RBAC checks
    assert client.post(f"/api/v1/rca/analyze/{inc_id}", json={}, headers={}).status_code == 401
    assert client.post(f"/api/v1/rca/analyze/{inc_id}", json={}, headers=tok_v).status_code == 403

    # Run twice -> versioned history preserved (iteration 1 & iteration 2!)
    r1 = client.post(f"/api/v1/rca/analyze/{inc_id}", json={"mode": "ONLINE", "max_hops": 1}, headers=tok_o)
    r2 = client.post(f"/api/v1/rca/analyze/{inc_id}", json={"mode": "RETROSPECTIVE", "max_hops": 1}, headers=tok_o)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["analysis"]["iteration_no"] == 1
    assert r2.json()["analysis"]["iteration_no"] == 2
    assert r1.json()["analysis"]["analysis_status"] == "INSUFFICIENT_EVIDENCE"

    r_hist = client.get(f"/api/v1/rca/incidents/{inc_id}/history", headers=tok_v)
    assert r_hist.status_code == 200
    assert r_hist.json()["total"] == 2

    a1_id = r1.json()["analysis"]["analysis_id"]
    r_a1 = client.get(f"/api/v1/rca/analyses/{a1_id}", headers=tok_v)
    assert r_a1.status_code == 200
    assert r_a1.json()["analysis"]["iteration_no"] == 1

    r_ev = client.get(f"/api/v1/rca/incidents/{inc_id}/evidence", headers=tok_v)
    assert r_ev.status_code == 200
