"""Live integration test for Phase 6 RCA against real MySQL aura_ops, Prometheus, Loki, and Tempo."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str = "phase6-inttest") -> dict[str, str]:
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
    from backend.app.models import Incident

    with isolated_app_client() as (client, session_factory):
        svcs = client.get("/api/v1/services", headers=_auth_header_seed()).json()["items"]
        svc_id = next(s["service_id"] for s in svcs if s["name"] == "catalog-service")
        with session_factory() as db:
            db.add(
                Incident(
                    incident_key="AUTO-ISO-P6-SEED",
                    title="Isolated Phase 6 AUTO_DETECTED Seed",
                    severity="HIGH",
                    status="OPEN",
                    primary_service_id=svc_id,
                    source="AUTO_DETECTED",
                    is_baseline_known=False,
                )
            )
            db.commit()
        yield client


def _auth_header_seed() -> dict[str, str]:
    return _auth(Role.VIEWER)


def test_live_rca_analyze_real_incident_and_verify_persistence(live_client: TestClient) -> None:
    # Find an existing AUTO_DETECTED incident (or create MANUAL_TEST if none)
    r_list = live_client.get("/api/v1/incidents?source=AUTO_DETECTED&limit=1", headers=_auth(Role.VIEWER))
    assert r_list.status_code == 200
    items = r_list.json()["items"]
    assert len(items) >= 1
    inc_id = items[0]["incident_id"]

    r_run = live_client.post(
        f"/api/v1/rca/analyze/{inc_id}",
        json={"pre_minutes": 15, "incident_minutes": 15, "post_minutes": 5, "mode": "ONLINE", "max_hops": 1},
        headers=_auth(Role.OPERATOR),
    )
    assert r_run.status_code == 200
    body = r_run.json()
    analysis = body["analysis"]
    candidates = body["candidates"]
    assert analysis["analysis_status"] in ("COMPLETED", "INSUFFICIENT_EVIDENCE")
    assert len(candidates) >= 1
    assert all(c["causal_status"] == "CORRELATED" for c in candidates)
    assert all(c["probability"] is None for c in candidates)  # Phase 7 handles probabilities!
    assert analysis["explanation_json"]["claims"]["EXPERIMENTALLY_VALIDATED_CAUSE"] == []

    # Retrieve latest & specific historical analysis
    r_latest = live_client.get(f"/api/v1/rca/incidents/{inc_id}", headers=_auth(Role.VIEWER))
    assert r_latest.status_code == 200
    assert r_latest.json()["analysis"]["analysis_id"] == analysis["analysis_id"]

    r_ev = live_client.get(f"/api/v1/rca/incidents/{inc_id}/evidence", headers=_auth(Role.VIEWER))
    assert r_ev.status_code == 200

    # Verify audit hash chain remains intact
    r_chain = live_client.get("/api/v1/audit/verify-chain", headers=_auth(Role.ADMIN))
    assert r_chain.status_code == 200
    assert r_chain.json()["intact"] is True
