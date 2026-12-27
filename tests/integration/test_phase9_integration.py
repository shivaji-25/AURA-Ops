"""Live integration test for AURA-Ops Phase 9 SIMULATION_ONLY remediation pipeline."""

from __future__ import annotations

from collections.abc import Iterator
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.models import Incident
from backend.app.services import AuditService
from tests.integration._isolated_db import isolated_app_client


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
def live_env() -> Iterator[tuple[TestClient, sessionmaker[Session], int]]:
    with isolated_app_client() as (client, session_factory):
        svcs_resp = client.get("/api/v1/services", headers=_auth(Role.VIEWER, "phase9-viewer"))
        assert svcs_resp.status_code == 200
        cat_id = next(s["service_id"] for s in svcs_resp.json()["items"] if s["name"] == "catalog-service")
        with session_factory() as db:
            inc = Incident(
                incident_key="AUTO-ISO-P9-SEED",
                title="Isolated Phase 9 Remediation Seed",
                severity="HIGH",
                status="OPEN",
                primary_service_id=cat_id,
                source="AUTO_DETECTED",
                is_baseline_known=False,
            )
            db.add(inc)
            db.commit()
            inc_id = inc.incident_id
        r_rca = client.post(
            f"/api/v1/rca/analyze/{inc_id}",
            json={"max_hops": 1},
            headers=_auth(Role.OPERATOR, "phase9-op"),
        )
        assert r_rca.status_code == 200
        yield client, session_factory, inc_id


def test_live_remediation_approval_simulation_verification_and_audit(
    live_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    live_client, iso_session_factory, inc_id = live_env
    # Use isolated catalog-service incident without mutating shared aura_ops state
    r_rec = live_client.post(
        f"/api/v1/remediation/recommend/{inc_id}",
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

    # Isolated audit hash chain remains intact across all remediation writes
    with iso_session_factory() as sess:
        ok, _, broken = AuditService(sess).verify_chain()
        assert ok is True and broken is None
