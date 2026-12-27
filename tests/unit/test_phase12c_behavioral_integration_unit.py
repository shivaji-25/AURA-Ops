"""Unit tests for Phase 12C: behavioral RCA integration, diagnostics probes, scheduler & correlation."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Principal, Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.diagnostics import (
    ProbeDefinition,
    ProbeExecStatus,
    ProbeOutcome,
    ProbeRegistry,
    ProbeSelector,
    ReadOnlyProbeExecutor,
    check_probe_eligibility,
)
from backend.app.invariants import (
    BusinessObservation,
    map_evaluation_rows_to_rca_evidence,
)
from backend.app.main import create_app
from backend.app.models import Incident
from backend.app.services import (
    DiagnosticsService,
    InvariantScheduler,
    InvariantService,
    RcaService,
    RemediationService,
    ServiceRegistryService,
)

TEST_SECRET = "phase12c-unit-test-secret-minimum-32-chars-ok"


def _sqlite_session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class _FakeProm:
    def health_check(self) -> bool:
        return True

    def query_metric(self, *args, **kwargs):
        return SimpleNamespace(available=False, samples=[])

    def query_range(self, *args, **kwargs):
        return []

    def query_instant(self, service: str, metric: str):
        return SimpleNamespace(
            is_available=False,
            metric_value=None,
            summary_redacted=f"{metric} unavailable",
            external_ref=f"prom://{service}/{metric}",
        )


class _FakeLoki:
    def health_check(self) -> bool:
        return False

    def query_logs(self, *args, **kwargs):
        return []


class _FakeTempo:
    def health_check(self) -> bool:
        return False

    def search_traces(self, *args, **kwargs):
        return []


class _FakeCollector:
    def collect(self, inv):
        now = datetime.now(timezone.utc)
        if inv.invariant_code == "INV-06":
            return BusinessObservation(
                "INV-06", "api-gateway", "gateway_security", "gw", now,
                {"gateway_internal_http_status": 404}, "LIVE_API", "http://gateway/internal", 404, "NORMAL",
            )
        return BusinessObservation(
            inv.invariant_code, inv.primary_service, inv.workflow, None, now,
            {}, "RO_DB_VIEW", f"blocked://{inv.invariant_code}", None, "NORMAL",
        )


def test_map_evaluation_rows_preserves_all_four_stances_and_deduplicates() -> None:
    rows = [
        {"invariant_code": "INV-01", "service_name": "booking-service", "workflow_ref": "B1", "status": "FAILED", "explanation": "missing row", "source_type": "FIXTURE"},
        {"invariant_code": "INV-01", "service_name": "booking-service", "workflow_ref": "B1", "status": "FAILED", "explanation": "duplicate row", "source_type": "FIXTURE"},
        {"invariant_code": "INV-06", "service_name": "api-gateway", "workflow_ref": "gw", "status": "PASSED", "explanation": "404 blocked", "source_type": "LIVE_API"},
        {"invariant_code": "INV-03", "service_name": "payment-service", "workflow_ref": None, "status": "INSUFFICIENT_EVIDENCE", "explanation": "blocked RO view", "source_type": "RO_DB_VIEW"},
        {"invariant_code": "INV-05", "service_name": "booking-service", "workflow_ref": None, "status": "NOT_EVALUATED", "explanation": "disabled", "source_type": "RO_DB_VIEW"},
    ]
    mapped = map_evaluation_rows_to_rca_evidence(rows)
    assert len(mapped) == 4  # duplicate INV-01 suppressed
    by_code = {m.invariant_code: m for m in mapped}
    assert by_code["INV-01"].stance == "SUPPORTING"
    assert by_code["INV-01"].is_symptom_only is True
    assert by_code["INV-06"].stance == "CONTRADICTING"
    assert by_code["INV-03"].stance == "MISSING"
    assert by_code["INV-05"].stance == "NEUTRAL"


def test_end_to_end_behavioral_correlation_rca_diagnostics_and_insufficient_guard() -> None:
    SessionLocal = _sqlite_session_factory()
    db = SessionLocal()
    try:
        ServiceRegistryService(db, prometheus=None).sync_registry(refresh_health=False)
        inv_svc = InvariantService(db, collector=_FakeCollector(), cooldown_sec=300)
        op = Principal(subject="op-12c", role=Role.OPERATOR)

        # 1. INSUFFICIENT_EVIDENCE must NOT create an incident
        ev_miss = inv_svc.evaluate_one("INV-03", principal=op)
        assert ev_miss.status == "INSUFFICIENT_EVIDENCE"
        assert ev_miss.incident_id is None
        assert db.query(Incident).count() == 0

        # 2. Behavioral failure creates ONE deduplicated incident + evidence + anomaly
        obs_fail = BusinessObservation(
            "INV-01", "booking-service", "booking", "BK-12C-1", datetime.now(timezone.utc),
            {"booking_confirmed": True, "booking_record_exists": False, "seat_lock_consistent": False, "seat_locks": []},
            "FIXTURE", "fixture://INV-01/BK-12C-1", 200, "NORMAL",
        )
        ev1 = inv_svc.evaluate_one("INV-01", observation=obs_fail, principal=op)
        ev2 = inv_svc.evaluate_one("INV-01", observation=obs_fail, principal=op)
        assert ev1.incident_id is not None
        assert ev2.incident_id == ev1.incident_id
        assert db.query(Incident).count() == 1

        # 3. Also evaluate INV-06 PASSED + INV-02 INSUFFICIENT on same service window
        inv_svc.evaluate_one("INV-06", principal=op)
        inv_svc.evaluate_one("INV-02", principal=op)

        # 4. Run RcaService -> ranker-v1.1 + baseline ranker-v1.0 preserved + symptom_only=True
        rca_svc = RcaService(db, prometheus=_FakeProm(), loki=_FakeLoki(), tempo=_FakeTempo(), include_invariants=True)
        analysis, candidates = rca_svc.run_analysis(ev1.incident_id, principal=op)
        assert analysis.ranking_version == "ranker-v1.1"
        assert "baseline_comparison_ranker_v1" in analysis.explanation_json
        assert analysis.explanation_json["baseline_comparison_ranker_v1"]["ranking_version"] == "ranker-v1.0"
        assert any("symptom_only=True" in lim for lim in analysis.explanation_json["limitations"])

        beh_cands = [c for c in candidates if c.cause_category == "DATA_CONSISTENCY_VIOLATION"]
        assert len(beh_cands) == 1
        assert beh_cands[0].supporting_evidence_json[0]["evidence_type"] == "INVARIANT"
        assert beh_cands[0].supporting_evidence_json[0]["is_symptom_only"] is True
        # No double counting of duplicate INV-01 rows
        assert len([e for e in beh_cands[0].supporting_evidence_json if e["rule_id"] == "INV-01"]) == 1

        # 5. Operational-only incident retains exact ranker-v1.0
        op_inc = Incident(
            incident_key="INC-OP-ONLY-12C",
            title="Operational only",
            severity="MEDIUM",
            status="OPEN",
            source="MANUAL_TEST",
            primary_service_id=1,
            created_by="op-12c",
            started_at=datetime(2025, 1, 1, 0, 0, 0),  # outside invariant time window
        )
        db.add(op_inc)
        db.commit()
        op_analysis, _ = rca_svc.run_analysis(op_inc.incident_id, principal=op)
        assert op_analysis.ranking_version == "ranker-v1.0"

        # 6. DiagnosticsService exposes all 9 probes, keeps behavioral probes LIKELIHOOD_UNAVAILABLE, and returns hints
        diag_svc = DiagnosticsService(
            db, prometheus=_FakeProm(), loki=_FakeLoki(), tempo=_FakeTempo(), evidence_collector=_FakeCollector()
        )
        util = diag_svc.get_utilities(ev1.incident_id, actor_role="OPERATOR")
        probe_map = {p["probe_code"]: p for p in util["probes"]}
        assert len(probe_map) == 9
        for bcode in ("probe_gateway_internal_block", "probe_showtime_overlap", "probe_booking_reviews"):
            assert probe_map[bcode]["eligible"] is False
            assert probe_map[bcode]["exclusion_reason"] == "LIKELIHOOD_UNAVAILABLE"
            assert probe_map[bcode]["expected_information_gain"] is None
            assert probe_map[bcode]["utility"] is None
        hint_codes = {h["invariant_code"] for h in util["behavioral_probe_hints"]}
        assert "INV-02" in hint_codes  # INSUFFICIENT_EVIDENCE on booking-service

        # 7. Remediation recommendation works downstream without mutating real state
        rem_svc = RemediationService(db)
        action, _approval = rem_svc.recommend(ev1.incident_id, principal=op)
        assert action is not None
        assert action.execution_mode == "SIMULATION_ONLY"
    finally:
        db.close()


def test_behavioral_probe_eligibility_and_executor_rate_limit() -> None:
    reg = ProbeRegistry.with_behavioral_probes()
    assert len(reg.list_all()) == 9
    p_inv06 = reg.get("probe_gateway_internal_block")
    assert p_inv06 is not None

    # Missing BEHAVIORAL_API source rejected
    res_no_src = check_probe_eligibility(
        p_inv06, target_service="api-gateway", actor_role="OPERATOR",
        budget_remaining=5.0, already_executed_codes=set(), in_cooldown_codes=set(),
        available_sources={"PROMETHEUS"}, remaining_time_sec=10.0,
    )
    assert res_no_src.eligible is False
    assert res_no_src.exclusion_reason == "SOURCE_UNAVAILABLE:BEHAVIORAL_API"

    # Rate limit rejected in eligibility
    res_rl = check_probe_eligibility(
        p_inv06, target_service="api-gateway", actor_role="OPERATOR",
        budget_remaining=5.0, already_executed_codes=set(), in_cooldown_codes=set(),
        available_sources={"BEHAVIORAL_API"}, remaining_time_sec=10.0,
        calls_in_last_minute=p_inv06.max_calls_per_minute,
    )
    assert res_rl.eligible is False
    assert res_rl.exclusion_reason == "RATE_LIMITED"

    # Zero-cost probe rejected by registry
    with pytest.raises(ValueError, match="strictly positive"):
        ProbeRegistry(probes=[ProbeDefinition(
            probe_code="bad", name="bad", probe_kind="ACTIVE_CHECK",
            adapter_type="HTTP_HEALTH", applicable_categories=("X",), purpose="bad", estimated_cost=0.0,
        )])

    # ReadOnlyProbeExecutor runs INV-06 safely and enforces per-minute rate limit
    tight = ProbeDefinition(
        **{**p_inv06.__dict__, "max_calls_per_minute": 1}
    )
    executor = ReadOnlyProbeExecutor(
        prometheus=_FakeProm(), loki=_FakeLoki(), tempo=_FakeTempo(), evidence_collector=_FakeCollector()
    )
    o1 = executor.execute(tight, target_service="api-gateway")
    assert o1.exec_status == ProbeExecStatus.SUCCESS
    assert o1.outcome_label == ProbeOutcome.NORMAL
    assert "LIKELIHOOD_UNAVAILABLE" in o1.summary_redacted
    o2 = executor.execute(tight, target_service="api-gateway")
    assert o2.exec_status == ProbeExecStatus.RATE_LIMITED


def test_invariant_scheduler_lifecycle_timeout_and_error_pause() -> None:
    async def _run():
        calls = 0

        def _ok_cycle():
            nonlocal calls
            calls += 1
            return {"evaluated_count": 11, "failed_count": 0, "insufficient_count": 10}

        sched = InvariantScheduler(interval_sec=60, cycle_fn=_ok_cycle, enabled=True, timeout_sec=2.0)
        entry = await sched.run_once()
        assert entry["status"] == "SUCCESS"
        assert entry["evaluated_count"] == 11
        assert sched.cycles_completed == 1

        # Disabled scheduler does not start background task
        dis = InvariantScheduler(interval_sec=60, cycle_fn=_ok_cycle, enabled=False)
        await dis.start()
        assert dis.running is False

        # Failing scheduler pauses after max_consecutive_errors (no infinite tight loop)
        def _fail_cycle():
            raise RuntimeError("boom")

        err_sched = InvariantScheduler(interval_sec=60, cycle_fn=_fail_cycle, enabled=True, max_consecutive_errors=2)
        await err_sched.run_once()
        assert err_sched.paused_due_to_errors is False
        await err_sched.run_once()
        assert err_sched.paused_due_to_errors is True
        assert err_sched.cycles_failed == 2
        assert err_sched.last_error == "RuntimeError"

    asyncio.run(_run())


def test_scheduler_status_and_probes_api_rbac() -> None:
    SessionLocal = _sqlite_session_factory()
    app = create_app()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True
    )
    client = TestClient(app)
    tok_v = {"Authorization": f"Bearer {create_access_token('v', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_op = {"Authorization": f"Bearer {create_access_token('op', Role.OPERATOR, secret=TEST_SECRET)}"}

    assert client.get("/api/v1/invariants/scheduler/status").status_code == 401
    r_sched = client.get("/api/v1/invariants/scheduler/status", headers=tok_v)
    assert r_sched.status_code == 200
    assert "history" in r_sched.json()
    assert "paused_due_to_errors" in r_sched.json()

    assert client.get("/api/v1/diagnostics/probes", headers=tok_v).status_code == 403
    r_probes = client.get("/api/v1/diagnostics/probes", headers=tok_op)
    assert r_probes.status_code == 200
    body = r_probes.json()
    assert body["operational_count"] == 6
    assert body["behavioral_count"] == 3
    assert len(body["probes"]) == 9
