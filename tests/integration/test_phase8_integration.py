"""Live integration tests for AURA-Ops Phase 8 behavioral invariant observability."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_session_factory
from backend.app.services import AuditService
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str = "phase8-inttest") -> dict[str, str]:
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
def live_env():
    with isolated_app_client() as (client, session_factory):
        yield client, session_factory


@pytest.fixture(scope="module")
def live_client(live_env) -> TestClient:
    return live_env[0]


def test_live_invariants_all_11_and_ro_db_isolation(live_client: TestClient) -> None:
    # 1. Verify aura_ops_app STILL has ZERO access to cinebook_* business schemas
    sess = get_session_factory()()
    try:
        with pytest.raises(OperationalError):
            sess.execute(text("SELECT 1 FROM cinebook_booking.booking LIMIT 1"))
    finally:
        sess.close()

    # 2. List all 11 registered invariants
    r_list = live_client.get("/api/v1/invariants", headers=_auth(Role.VIEWER))
    assert r_list.status_code == 200
    defs = r_list.json()
    assert len(defs) == 11

    # 3. Live evaluate-all (read-only)
    r_all = live_client.post("/api/v1/invariants/evaluate-all", headers=_auth(Role.OPERATOR))
    assert r_all.status_code == 200
    rows = {row["invariant_code"]: row for row in r_all.json()}
    assert len(rows) == 11

    # INV-06 MUST PASS live (api-gateway blocks /internal/ with HTTP 404)
    assert rows["INV-06"]["status"] == "PASSED"
    assert rows["INV-06"]["http_status"] == 404
    assert rows["INV-06"]["source_type"] == "LIVE_API"

    # INV-08 & INV-09 honestly report PASSED or INSUFFICIENT_EVIDENCE (never faked)
    assert rows["INV-08"]["status"] in ("PASSED", "INSUFFICIENT_EVIDENCE")
    assert rows["INV-09"]["status"] in ("PASSED", "INSUFFICIENT_EVIDENCE")

    # All 8 RO_DB_VIEW invariants MUST return INSUFFICIENT_EVIDENCE (no unauthorized DB access)
    for code in ("INV-01", "INV-02", "INV-03", "INV-04", "INV-05", "INV-07", "INV-10", "INV-11"):
        assert rows[code]["status"] == "INSUFFICIENT_EVIDENCE", f"{code} expected INSUFFICIENT_EVIDENCE, got {rows[code]['status']}"
        assert rows[code]["data_quality"] == "MISSING"

    # Summary endpoint reflects real persisted rows
    r_sum = live_client.get("/api/v1/invariants/summary", headers=_auth(Role.VIEWER))
    assert r_sum.status_code == 200
    assert r_sum.json()["total_registered"] == 11
    assert r_sum.json()["total_evaluations"] >= 11


def test_live_fixture_behavioral_anomaly_incident_persistence_and_audit(live_env) -> None:
    live_client, iso_session_factory = live_env
    payload = {
        "workflow_ref": "BK-LIVE-FIXTURE-P8",
        "http_status": 200,
        "infrastructure_status": "NORMAL",
        "source_type": "FIXTURE",
        "data": {
            "booking_confirmed": True,
            "booking_record_exists": False,
            "seat_lock_consistent": False,
            "seat_locks": [(999, "Z1")],
        },
    }
    r1 = live_client.post("/api/v1/invariants/INV-01/evaluate", json=payload, headers=_auth(Role.OPERATOR))
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "FAILED"
    assert b1["anomaly_kind"] == "BEHAVIORAL_ANOMALY"
    assert b1["incident_id"] is not None
    assert b1["evidence_id"] is not None
    assert b1["anomaly_id"] is not None

    # Repeat evaluation within cooldown deduplicates incident
    r2 = live_client.post("/api/v1/invariants/INV-01/evaluate", json=payload, headers=_auth(Role.OPERATOR))
    assert r2.status_code == 200
    assert r2.json()["incident_id"] == b1["incident_id"]

    # Isolated audit hash chain remains intact after Phase 8 writes
    sess = iso_session_factory()
    try:
        ok, _, broken_id = AuditService(sess).verify_chain()
        assert ok is True and broken_id is None
    finally:
        sess.close()
