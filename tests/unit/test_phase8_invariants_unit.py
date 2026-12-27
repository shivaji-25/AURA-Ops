"""Isolated unit tests for AURA-Ops Phase 8 behavioral invariant observability (fixtures ONLY)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Principal, Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.invariants import (
    AnomalyKind,
    BehavioralInvariantDef,
    BusinessObservation,
    EvaluationStatus,
    EvaluationStrategy,
    EvidenceAvailability,
    InvariantCategory,
    InvariantCondition,
    InvariantEvaluationEngine,
    InvariantRegistry,
    TemporalConsistencyValidator,
    compute_behavioral_evaluation_metrics,
    map_evaluations_to_rca_evidence,
    suggest_behavioral_probes,
)
from backend.app.main import create_app
from backend.app.models import AuditEvent, Incident
from backend.app.services import AuditService, InvariantService, ServiceRegistryService

TEST_SECRET = "phase8-unit-test-secret-minimum-32-chars-long"


def _sqlite_session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def test_registry_contains_11_verified_invariants_and_rejects_invalid_rules() -> None:
    reg = InvariantRegistry()
    all_defs = reg.list_all()
    assert len(all_defs) == 11
    codes = {d.invariant_code for d in all_defs}
    assert codes == {f"INV-{i:02d}" for i in range(1, 12)}

    # Reject duplicate registration
    with pytest.raises(ValueError, match="Duplicate"):
        reg.register(all_defs[0])

    # Reject disallowed operator (no eval/exec/arbitrary SQL)
    bad = BehavioralInvariantDef(
        invariant_code="INV-99",
        phase0_alias="INV-99",
        name="Unsafe",
        description="Unsafe",
        category=InvariantCategory.STATE_CONSISTENCY,
        related_services=("booking-service",),
        primary_service="booking-service",
        workflow="test",
        precondition_field=None,
        conditions=(InvariantCondition(operator="eval_python", field_path="x"),),
        required_evidence_sources=("FIXTURE",),
        availability=EvidenceAvailability.REQUIRES_RO_DB_APPROVAL,
        severity="HIGH",
        source_file_ref="test",
    )
    with pytest.raises(ValueError, match="Disallowed operator"):
        reg.register(bad)


def test_inv01_http200_normal_infra_missing_booking_is_behavioral_anomaly() -> None:
    """Flagship Phase 8 scenario: HTTP 200 + NORMAL infra + missing booking record -> FAILED / BEHAVIORAL_ANOMALY."""
    reg = InvariantRegistry()
    eng = InvariantEvaluationEngine(registry=reg)
    inv01 = reg.get("INV-01")
    assert inv01 is not None

    obs = BusinessObservation(
        invariant_code="INV-01",
        service_name="booking-service",
        workflow="booking",
        workflow_ref="BK-FIXTURE-001",
        observed_at=datetime.now(timezone.utc),
        data={
            "booking_confirmed": True,
            "booking_record_exists": False,  # <-- business inconsistency!
            "seat_lock_consistent": False,
            "seat_locks": [(101, "A1")],
        },
        source_type="FIXTURE",
        external_ref="fixture://inv01/missing-booking",
        http_status=200,
        infrastructure_status="NORMAL",
    )
    res = eng.evaluate(inv01, obs)
    assert res.status == EvaluationStatus.FAILED
    assert res.anomaly_kind == AnomalyKind.BEHAVIORAL_ANOMALY
    assert res.severity == "HIGH"
    assert res.should_create_incident is True
    assert res.http_status == 200
    assert res.infrastructure_status == "NORMAL"
    assert "HTTP 200" in res.explanation


def test_passed_missing_stale_pending_disabled_precondition_and_duplicate() -> None:
    reg = InvariantRegistry()
    temporal = TemporalConsistencyValidator()
    eng = InvariantEvaluationEngine(registry=reg, temporal_validator=temporal)
    now = datetime.now(timezone.utc)
    inv01 = reg.get("INV-01")
    assert inv01 is not None

    # 1. PASSED
    r_ok = eng.evaluate(
        inv01,
        BusinessObservation(
            "INV-01", "booking-service", "booking", "ok-1", now,
            {"booking_confirmed": True, "booking_record_exists": True, "seat_lock_consistent": True, "seat_locks": [(1, "A1"), (1, "A2")]},
            "FIXTURE", "fixture://ok", 200, "NORMAL",
        ),
        now_utc=now,
    )
    assert r_ok.status == EvaluationStatus.PASSED
    assert r_ok.should_create_incident is False

    # 2. Missing evidence -> INSUFFICIENT_EVIDENCE (never PASSED or FAILED)
    r_miss = eng.evaluate(
        inv01,
        BusinessObservation("INV-01", "booking-service", "booking", "miss-1", now, {}, "RO_DB_VIEW", None, None, "UNKNOWN"),
        now_utc=now,
    )
    assert r_miss.status == EvaluationStatus.INSUFFICIENT_EVIDENCE
    assert r_miss.data_quality == "MISSING"
    assert r_miss.should_create_incident is False

    # 3. Stale evidence -> INSUFFICIENT_EVIDENCE (STALE)
    r_stale = eng.evaluate(
        inv01,
        BusinessObservation(
            "INV-01", "booking-service", "booking", "stale-1", now - timedelta(hours=2),
            {"booking_confirmed": True, "booking_record_exists": False}, "FIXTURE", None, 200, "NORMAL",
        ),
        now_utc=now,
    )
    assert r_stale.status == EvaluationStatus.INSUFFICIENT_EVIDENCE
    assert r_stale.data_quality == "STALE"

    # 4. Async pending within grace period -> INSUFFICIENT_EVIDENCE (PENDING)
    r_pend = eng.evaluate(
        inv01,
        BusinessObservation(
            "INV-01", "booking-service", "booking", "pend-1", now - timedelta(seconds=3),
            {"booking_confirmed": True, "booking_record_exists": False}, "FIXTURE", None, 200, "NORMAL", is_pending=True,
        ),
        now_utc=now,
    )
    assert r_pend.status == EvaluationStatus.INSUFFICIENT_EVIDENCE
    assert r_pend.data_quality == "PENDING"

    # 5. Precondition False -> NOT_EVALUATED
    r_pre = eng.evaluate(
        inv01,
        BusinessObservation("INV-01", "booking-service", "booking", "pre-1", now, {"booking_confirmed": False}, "FIXTURE"),
        now_utc=now,
    )
    assert r_pre.status == EvaluationStatus.NOT_EVALUATED

    # 6. Duplicate observation suppressed
    obs_dup = BusinessObservation(
        "INV-01", "booking-service", "booking", "dup-1", now,
        {"booking_confirmed": True, "booking_record_exists": True, "seat_lock_consistent": True, "seat_locks": []},
        "FIXTURE", duplicate_key="evt-123",
    )
    assert eng.evaluate(inv01, obs_dup, now_utc=now).status == EvaluationStatus.PASSED
    assert eng.evaluate(inv01, obs_dup, now_utc=now).status == EvaluationStatus.NOT_EVALUATED

    # 7. Disabled invariant -> NOT_EVALUATED
    disabled = BehavioralInvariantDef(**{**inv01.__dict__, "is_enabled": False})
    assert eng.evaluate(disabled, obs_dup, now_utc=now).status == EvaluationStatus.NOT_EVALUATED


def test_cross_service_temporal_overlap_and_combined_anomaly() -> None:
    reg = InvariantRegistry()
    eng = InvariantEvaluationEngine(registry=reg)
    now = datetime.now(timezone.utc)

    # INV-08 overlapping showtimes on degraded infra -> COMBINED_ANOMALY
    inv08 = reg.get("INV-08")
    assert inv08 is not None
    r_ov = eng.evaluate(
        inv08,
        BusinessObservation(
            "INV-08", "catalog-service", "catalog_showtime", "show-1", now,
            {"showtime_intervals": [
                {"group_key": "T1:S1:2026-12-25", "start": "10:00", "end": "12:30"},
                {"group_key": "T1:S1:2026-12-25", "start": "12:00", "end": "14:00"},
            ]},
            "FIXTURE", None, 200, "DEGRADED",
        ),
        now_utc=now,
    )
    assert r_ov.status == EvaluationStatus.FAILED
    assert r_ov.anomaly_kind == AnomalyKind.COMBINED_ANOMALY

    # INV-10 settlement overpayment (baseline known defect)
    inv10 = reg.get("INV-10")
    assert inv10 is not None
    r_set = eng.evaluate(
        inv10,
        BusinessObservation(
            "INV-10", "admin-service", "settlement", "own-1", now,
            {"settlement_present": True, "total_paid": 1500.0, "owner_share": 1000.0},
            "FIXTURE", None, 200, "NORMAL",
        ),
        now_utc=now,
    )
    assert r_set.status == EvaluationStatus.FAILED
    assert r_set.is_baseline_known_defect is True
    assert r_set.anomaly_kind == AnomalyKind.BEHAVIORAL_ANOMALY


def test_rca_diagnostics_and_evaluation_metrics_integration() -> None:
    reg = InvariantRegistry()
    eng = InvariantEvaluationEngine(registry=reg)
    now = datetime.now(timezone.utc)
    inv01 = reg.get("INV-01")
    inv06 = reg.get("INV-06")
    assert inv01 and inv06

    r_fail = eng.evaluate(inv01, BusinessObservation("INV-01", "booking-service", "booking", "b1", now, {"booking_confirmed": True, "booking_record_exists": False, "seat_lock_consistent": True, "seat_locks": []}, "FIXTURE", None, 200, "NORMAL"), now_utc=now)
    r_pass = eng.evaluate(inv06, BusinessObservation("INV-06", "api-gateway", "gateway_security", "gw", now, {"gateway_internal_http_status": 404}, "LIVE_API", None, 404, "NORMAL"), now_utc=now)

    # RCA integration deduplicates identical keys and flags symptom-only
    rca_ev = map_evaluations_to_rca_evidence([r_fail, r_fail, r_pass])
    assert len(rca_ev) == 2
    by_code = {e.invariant_code: e for e in rca_ev}
    assert by_code["INV-01"].stance == "SUPPORTING"
    assert by_code["INV-01"].is_symptom_only is True
    assert by_code["INV-06"].stance == "CONTRADICTING"

    # Active observability hints honestly report LIKELIHOOD_UNAVAILABLE
    hints = suggest_behavioral_probes(["INV-06", "INV-01"])
    assert hints[0].probe_code == "probe_gateway_internal_block"
    assert hints[0].likelihood_status == "LIKELIHOOD_UNAVAILABLE"
    assert hints[1].probe_code is None
    assert hints[1].likelihood_status == "LIKELIHOOD_UNAVAILABLE"

    # Evaluation metrics helper
    m = compute_behavioral_evaluation_metrics(
        y_true=[True, False],
        y_pred=[True, False],
        results=[r_fail, r_pass],
        strategy=EvaluationStrategy.COMBINED,
    )
    assert m.precision == 1.0
    assert m.recall == 1.0
    assert m.f1_score == 1.0
    assert m.evaluation_coverage == 1.0


def test_incident_creation_dedup_audit_and_api_rbac() -> None:
    SessionLocal = _sqlite_session_factory()
    db = SessionLocal()
    try:
        ServiceRegistryService(db, prometheus=None).sync_registry(refresh_health=False)
        svc = InvariantService(db, cooldown_sec=300)
        op = Principal(subject="op-test", role=Role.OPERATOR)

        obs = BusinessObservation(
            invariant_code="INV-01",
            service_name="booking-service",
            workflow="booking",
            workflow_ref="BK-DEDUP-1",
            observed_at=datetime.now(timezone.utc),
            data={"booking_confirmed": True, "booking_record_exists": False, "seat_lock_consistent": False, "seat_locks": []},
            source_type="FIXTURE",
            external_ref="fixture://dedup-1",
            http_status=200,
            infrastructure_status="NORMAL",
        )
        ev1 = svc.evaluate_one("INV-01", observation=obs, principal=op)
        ev2 = svc.evaluate_one("INV-01", observation=obs, principal=op)
        assert ev1.status == "FAILED"
        assert ev1.incident_id is not None
        assert ev2.incident_id == ev1.incident_id  # deduplicated!
        assert db.query(Incident).count() == 1
        assert db.query(AuditEvent).count() >= 2
        ok, _, broken_id = AuditService(db).verify_chain()
        assert ok is True and broken_id is None
    finally:
        db.close()

    # API RBAC tests
    SessionLocal2 = _sqlite_session_factory()
    app = create_app()

    def _override_db():
        s = SessionLocal2()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True)
    client = TestClient(app)

    tok_v = {"Authorization": f"Bearer {create_access_token('v', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_op = {"Authorization": f"Bearer {create_access_token('o', Role.OPERATOR, secret=TEST_SECRET)}"}

    assert client.get("/api/v1/invariants").status_code == 401
    r_list = client.get("/api/v1/invariants", headers=tok_v)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 11
    assert client.get("/api/v1/invariants/summary", headers=tok_v).status_code == 200
    assert client.get("/api/v1/invariants/violations", headers=tok_v).status_code == 200
    assert client.post("/api/v1/invariants/INV-01/evaluate", json={}, headers=tok_v).status_code == 403

    r_eval = client.post(
        "/api/v1/invariants/INV-01/evaluate",
        json={
            "workflow_ref": "BK-API-TEST",
            "http_status": 200,
            "infrastructure_status": "NORMAL",
            "source_type": "FIXTURE",
            "data": {"booking_confirmed": True, "booking_record_exists": False, "seat_lock_consistent": False, "seat_locks": []},
        },
        headers=tok_op,
    )
    assert r_eval.status_code == 200
    body = r_eval.json()
    assert body["status"] == "FAILED"
    assert body["anomaly_kind"] == "BEHAVIORAL_ANOMALY"
    assert body["incident_id"] is not None

    # operational_only=true excludes FIXTURE/SIMULATED/MANUAL_TEST while preserving DB rows
    assert client.get("/api/v1/invariants/summary", headers=tok_v).json()["total_evaluations"] == 1
    assert client.get("/api/v1/invariants/summary?operational_only=true", headers=tok_v).json()["total_evaluations"] == 0
    assert len(client.get("/api/v1/invariants/evaluations?operational_only=true", headers=tok_v).json()) == 0
    assert len(client.get("/api/v1/invariants/violations?operational_only=true", headers=tok_v).json()) == 0
