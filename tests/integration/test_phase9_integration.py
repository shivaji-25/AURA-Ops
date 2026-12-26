"""Live integration test for AURA-Ops Phase 9 SIMULATION_ONLY remediation pipeline."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_session_factory
from backend.app.main import create_app
from backend.app.models import Incident, RcaAnalysis
from backend.app.services import AuditService


def _auth(role: Role, sub: str) -> dict[str, str]:
    cfg = get_settings()
    tok = create_access_token(
        sub,
        role,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def live_client() -> TestClient:
    with TestClient(create_app()) as client:
        yield client


def test_live_remediation_approval_simulation_verification_and_audit(live_client: TestClient) -> None:
    # Use existing live incident 10 (catalog-service) without mutating its status
    r_rec = live_client.post(
        "/api/v1/remediation/recommend/10",
        json={
            "target_service": "catalog-service",
            "top_cause_category": "SERVICE_UNAVAILABLE",
            "evidence_coverage": 0.75,
            "normalized_entropy": 0.45,
        },
        headers=_auth(Role.OPERATOR, "phase9-op"),
    )
    assert r_rec.status_code == 200
    rec = r_rec.json()["recommendation"]
    apr = r_rec.json()["approval"]
    assert rec["execution_mode"] == "SIMULATION_ONLY"
    assert apr is not None and apr["status"] == "PENDING"

    # Approve via separate APPROVER identity
    r_apr = live_client.post(
        f"/api/v1/approvals/{apr['approval_id']}/approve",
        json={"rationale": "Phase 9 live simulation test"},
        headers=_auth(Role.APPROVER, "phase9-approver"),
    )
    assert r_apr.status_code == 200
    assert r_apr.json()["status"] == "APPROVED"

    # Simulate with unique idempotency key
    idem = f"LIVE-P9-{uuid.uuid4().hex[:10]}"
    r_sim = live_client.post(
        f"/api/v1/remediation/simulate/{rec['action_id']}",
        json={"idempotency_key": idem, "scenario": "SIMULATED_SUCCESS"},
        headers=_auth(Role.OPERATOR, "phase9-op"),
    )
    assert r_sim.status_code == 200
    ex = r_sim.json()["execution"]
    ver = r_sim.json()["verification"]
    assert ex["execution_mode"] == "SIMULATION_ONLY"
    assert ver["observation_kind"] == "SIMULATED_VERIFICATION"
    assert ver["status"] == "VERIFIED_SUCCESS"
    assert ver["invariants_passed"] is None  # Never falsely claim RO-DB invariants passed

    # Audit hash chain remains intact across all 16 tables
    sess = get_session_factory()()
    try:
        ok, _, broken = AuditService(sess).verify_chain()
        assert ok is True and broken is None
    finally:
        sess.close()
