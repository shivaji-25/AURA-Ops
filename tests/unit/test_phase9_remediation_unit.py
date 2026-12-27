"""Isolated unit tests for AURA-Ops Phase 9 safe & progressive remediation (SIMULATION_ONLY)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.main import create_app
from backend.app.models import Incident, RcaAnalysis
from backend.app.rca.dependency_graph import ServiceDependencyGraph
from backend.app.remediation import (
    ApprovalStatus,
    ExecutionMode,
    PolicyDecision,
    RecommendationContext,
    RecoveryActionDef,
    RecoveryActionRegistry,
    Reversibility,
    RollbackEscalationOutcome,
    SimulationScenario,
    VerificationStatus,
    analyze_blast_radius,
    check_separation_of_duties,
    compute_binding_hash,
    evaluate_rollback_or_escalation,
    is_approval_usable,
    recommend_recovery,
    run_simulation,
    summarize_remediation_metrics,
    verify_simulated_recovery,
)
from backend.app.services import AuditService, ServiceRegistryService

TEST_SECRET = "phase9-unit-test-secret-minimum-32-chars-long"


def _sqlite_env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def test_registry_enforces_simulation_only_and_rejects_duplicates() -> None:
    reg = RecoveryActionRegistry()
    actions = reg.list_all()
    assert len(actions) == 9
    for a in actions:
        assert a.execution_mode == ExecutionMode.SIMULATION_ONLY

    with pytest.raises(ValueError, match="Duplicate"):
        reg.register(actions[0])

    # Non-simulation mode must raise
    with pytest.raises(ValueError, match="SIMULATION_ONLY"):
        reg.register(
            RecoveryActionDef(
                action_code="REAL_RESTART",
                name="Unsafe",
                description="Unsafe",
                applicable_categories=(),
                applicable_service_types=(),
                risk_level="HIGH",
                reversibility=Reversibility.REVERSIBLE,
                expected_effect="none",
                approval_required=True,
                max_blast_radius_nodes=1,
                verification_criteria=("ok",),
                rollback_action_code=None,
                execution_mode="REAL",  # type: ignore[arg-type]
            )
        )


def test_recommendation_unknown_insufficient_sensitive_and_blast_radius() -> None:
    g = ServiceDependencyGraph()
    # Unknown root cause -> COLLECT_ADDITIONAL_EVIDENCE
    r_unk = recommend_recovery(RecommendationContext(incident_id=1, target_service="catalog-service", top_cause_category="UNKNOWN_CAUSE"), graph=g)
    assert r_unk.action_code == "COLLECT_ADDITIONAL_EVIDENCE"
    assert r_unk.status == "ADDITIONAL_DIAGNOSIS_REQUIRED"

    # Low evidence coverage -> INSUFFICIENT_EVIDENCE
    r_low = recommend_recovery(RecommendationContext(incident_id=1, target_service="catalog-service", rca_analysis_id="RCA-1", top_cause_category="MEMORY_PRESSURE", evidence_coverage=0.1), graph=g)
    assert r_low.status == "INSUFFICIENT_EVIDENCE"

    # Sensitive transaction mismatch -> ESCALATE_TO_OPERATOR
    r_sens = recommend_recovery(RecommendationContext(incident_id=1, target_service="payment-service", rca_analysis_id="RCA-1", top_cause_category="CROSS_SERVICE_TX_MISMATCH", evidence_coverage=0.8), graph=g)
    assert r_sens.action_code == "ESCALATE_TO_OPERATOR"
    assert r_sens.status == "MANUAL_REVIEW_REQUIRED"

    # Unknown target in blast radius
    br = analyze_blast_radius(g, "nonexistent-service")
    assert br.status == "UNKNOWN_BLAST_RADIUS"

    # Cyclic graph handled safely (catalog <-> booking)
    br_cat = analyze_blast_radius(g, "catalog-service", max_hops=2)
    assert br_cat.status == "BOUNDED"
    assert br_cat.affected_count >= 2


def test_approval_binding_expiration_and_separation_of_duties() -> None:
    now = datetime.now(timezone.utc)
    bh = compute_binding_hash(recommendation_uid="REC-1", target_service="booking-service", action_code="SIMULATE_SERVICE_RESTART", rca_analysis_id="RCA-1", policy_version="policy-v1.0")
    bh_changed = compute_binding_hash(recommendation_uid="REC-1", target_service="payment-service", action_code="SIMULATE_SERVICE_RESTART", rca_analysis_id="RCA-1", policy_version="policy-v1.0")

    ok, _ = is_approval_usable(status=ApprovalStatus.APPROVED.value, expires_at=now + timedelta(minutes=5), expected_binding_hash=bh, actual_binding_hash=bh, now_utc=now)
    assert ok is True

    ok_exp, _ = is_approval_usable(status=ApprovalStatus.APPROVED.value, expires_at=now - timedelta(seconds=1), expected_binding_hash=bh, actual_binding_hash=bh, now_utc=now)
    assert ok_exp is False

    ok_tamper, _ = is_approval_usable(status=ApprovalStatus.APPROVED.value, expires_at=now + timedelta(minutes=5), expected_binding_hash=bh, actual_binding_hash=bh_changed, now_utc=now)
    assert ok_tamper is False

    sod_bad, _ = check_separation_of_duties(requested_by="op1", decided_by="op1", risk_level="HIGH")
    assert sod_bad is False
    sod_ok, _ = check_separation_of_duties(requested_by="op1", decided_by="approver1", risk_level="HIGH")
    assert sod_ok is True


def test_simulation_verification_rollback_and_metrics() -> None:
    reg = RecoveryActionRegistry()
    act = reg.get("SIMULATE_SERVICE_RESTART")
    assert act is not None

    # Success scenario (invariants stay None/unverified, never faked True!)
    sim_ok = run_simulation(action_code=act.action_code, target_service="booking-service", scenario=SimulationScenario.SIMULATED_SUCCESS)
    assert sim_ok.is_real_execution is False
    assert sim_ok.resolves_real_incident is False
    ver_ok = verify_simulated_recovery(sim_ok)
    assert ver_ok.status == VerificationStatus.VERIFIED_SUCCESS
    assert ver_ok.invariants_passed is None
    assert evaluate_rollback_or_escalation(act, ver_ok).outcome == RollbackEscalationOutcome.NONE

    # Partial recovery -> simulated rollback
    sim_part = run_simulation(action_code=act.action_code, target_service="booking-service", scenario=SimulationScenario.SIMULATED_PARTIAL_RECOVERY)
    ver_part = verify_simulated_recovery(sim_part)
    assert ver_part.status == VerificationStatus.PARTIAL_RECOVERY
    assert evaluate_rollback_or_escalation(act, ver_part).outcome == RollbackEscalationOutcome.SIMULATED_ROLLBACK_COMPLETED

    # Failure + simulated rollback failure
    sim_fail = run_simulation(action_code=act.action_code, target_service="booking-service", scenario=SimulationScenario.SIMULATED_FAILURE)
    ver_fail = verify_simulated_recovery(sim_fail)
    assert ver_fail.status == VerificationStatus.VERIFIED_FAILURE
    assert evaluate_rollback_or_escalation(act, ver_fail, simulate_rollback_failure=True).outcome == RollbackEscalationOutcome.SIMULATED_ROLLBACK_FAILED

    # Inconclusive -> manual intervention
    sim_inc = run_simulation(action_code=act.action_code, target_service="booking-service", scenario=SimulationScenario.SIMULATED_INCONCLUSIVE)
    ver_inc = verify_simulated_recovery(sim_inc)
    assert ver_inc.status == VerificationStatus.INCONCLUSIVE
    assert evaluate_rollback_or_escalation(act, ver_inc).outcome == RollbackEscalationOutcome.MANUAL_INTERVENTION_REQUIRED

    # Metrics summary
    ms = summarize_remediation_metrics(total_recommendations=4, unsafe_attempted=2, unsafe_rejected=2, simulations_total=2, simulations_succeeded=1, verifications_failed=1, rollbacks=1, escalations=1)
    assert ms.unsafe_rejection_rate == 1.0
    assert ms.provenance == "SIMULATION_ONLY_NOT_REAL_MTTR"


def test_end_to_end_api_workflow_rbac_idempotency_and_audit() -> None:
    SessionLocal = _sqlite_env()
    db = SessionLocal()
    ServiceRegistryService(db, prometheus=None).sync_registry(refresh_health=False)
    inc = Incident(incident_key="INC-P9-TEST", title="Catalog unavailable", severity="HIGH", status="OPEN", source="MANUAL_TEST", primary_service_id=3)
    db.add(inc)
    db.flush()
    rca = RcaAnalysis(analysis_id="RCA-P9-TEST", incident_id=inc.incident_id, iteration_no=1, analysis_status="COMPLETED", ranking_version="ranker-v1.0", graph_version="graph-v1.0")
    db.add(rca)
    db.commit()
    inc_id = inc.incident_id
    db.close()

    app = create_app()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True)
    client = TestClient(app)

    tok_v = {"Authorization": f"Bearer {create_access_token('viewer1', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_op = {"Authorization": f"Bearer {create_access_token('op1', Role.OPERATOR, secret=TEST_SECRET)}"}
    tok_ap = {"Authorization": f"Bearer {create_access_token('approver1', Role.APPROVER, secret=TEST_SECRET)}"}

    assert client.get("/api/v1/remediation/actions").status_code == 401
    assert client.get("/api/v1/remediation/actions", headers=tok_v).status_code == 403
    assert len(client.get("/api/v1/remediation/actions", headers=tok_op).json()) == 9
    assert client.post(f"/api/v1/remediation/recommend/{inc_id}", json={}, headers=tok_v).status_code == 403

    r_rec = client.post(
        f"/api/v1/remediation/recommend/{inc_id}",
        json={"target_service": "catalog-service", "top_cause_category": "SERVICE_UNAVAILABLE", "evidence_coverage": 0.75, "normalized_entropy": 0.4},
        headers=tok_op,
    )
    assert r_rec.status_code == 200
    rec_id = r_rec.json()["recommendation"]["action_id"]
    apr_id = r_rec.json()["approval"]["approval_id"]

    # Simulating BEFORE approval must be blocked (403)
    assert client.post(f"/api/v1/remediation/simulate/{rec_id}", json={}, headers=tok_op).status_code == 403

    # Viewer/Operator cannot approve (403)
    assert client.post(f"/api/v1/approvals/{apr_id}/approve", json={}, headers=tok_op).status_code == 403

    # Approver approves
    assert client.post(f"/api/v1/approvals/{apr_id}/approve", json={"rationale": "Safe simulation"}, headers=tok_ap).status_code == 200

    # Simulate (idempotent replay returns identical execution_uid)
    s1 = client.post(f"/api/v1/remediation/simulate/{rec_id}", json={"idempotency_key": "IDEM-P9-1", "scenario": "SIMULATED_SUCCESS"}, headers=tok_op)
    s2 = client.post(f"/api/v1/remediation/simulate/{rec_id}", json={"idempotency_key": "IDEM-P9-1", "scenario": "SIMULATED_SUCCESS"}, headers=tok_op)
    assert s1.status_code == 200 and s2.status_code == 200
    assert s1.json()["execution"]["execution_uid"] == s2.json()["execution"]["execution_uid"]
    assert s1.json()["verification"]["status"] == "VERIFIED_SUCCESS"

    # Real incident MUST remain OPEN (simulation never resolves real incident)
    db2 = SessionLocal()
    try:
        assert db2.query(Incident).filter(Incident.incident_id == inc_id).first().status == "OPEN"
        ok, _, broken = AuditService(db2).verify_chain()
        assert ok is True and broken is None
    finally:
        db2.close()

    # operational_only=true excludes records linked to MANUAL_TEST/SIMULATED/FIXTURE incidents
    assert len(client.get("/api/v1/remediation/recommendations", headers=tok_op).json()) == 1
    assert len(client.get("/api/v1/remediation/recommendations?operational_only=true", headers=tok_op).json()) == 0
    assert len(client.get("/api/v1/approvals?operational_only=true", headers=tok_op).json()) == 0
    assert len(client.get("/api/v1/verification/executions", headers=tok_op).json()) == 1
    assert len(client.get("/api/v1/verification/executions?operational_only=true", headers=tok_op).json()) == 0
