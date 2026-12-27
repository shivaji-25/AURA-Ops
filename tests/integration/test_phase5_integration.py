"""Live integration tests for AURA-Ops Phase 5 anomaly detection pipeline (real MySQL + Prometheus)."""

from __future__ import annotations

import urllib.request

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str = "phase5-inttest") -> dict[str, str]:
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
def live_client():
    with isolated_app_client() as (client, _session_factory):
        yield client


def test_live_detection_baselines_training_and_sweep(live_client: TestClient) -> None:
    # Generate normal CineBook traffic first (non-destructive)
    with urllib.request.urlopen("http://localhost:8080/api/catalog/theaters", timeout=10) as resp:
        assert resp.status == 200

    # Ensure registry synced
    r_sync = live_client.post("/api/v1/services/sync", headers=_auth(Role.ADMIN))
    assert r_sync.status_code == 200
    assert r_sync.json()["total"] == 9

    # Check baselines snapshot on real Prometheus telemetry
    r_base = live_client.get(
        "/api/v1/detection/baselines",
        params={"window_minutes": 15, "service_name": "catalog-service"},
        headers=_auth(Role.VIEWER),
    )
    assert r_base.status_code == 200
    baselines = r_base.json()["baselines"]
    assert len(baselines) >= 6

    # Train Isolation Forest on real historical telemetry (reports READY or honest MODEL_NOT_READY)
    r_train = live_client.post(
        "/api/v1/detection/train",
        json={"service_names": ["catalog-service", "frontend"], "window_minutes": 60, "step_sec": 15},
        headers=_auth(Role.ADMIN),
    )
    assert r_train.status_code == 200
    by_svc = {x["service_name"]: x for x in r_train.json()["results"]}
    assert by_svc["frontend"]["status"] == "MODEL_NOT_READY"
    assert by_svc["catalog-service"]["status"] in ("READY", "MODEL_NOT_READY")

    # Run full live detection sweep across all 9 services (missing exporters must NOT cause errors/false failures)
    r_run = live_client.post(
        "/api/v1/detection/run",
        json={"window_minutes": 30, "step_sec": 15},
        headers=_auth(Role.OPERATOR),
    )
    assert r_run.status_code == 200
    run_body = r_run.json()
    assert run_body["evaluated_services"] == 9
    assert run_body["total_checks"] >= 10
    assert run_body["unavailable_or_missing_checks"] >= 1  # frontend/mysql-db explicitly reported

    # Verify summary and status endpoints
    r_sum = live_client.get("/api/v1/anomalies/summary", headers=_auth(Role.VIEWER))
    assert r_sum.status_code == 200
    r_st = live_client.get("/api/v1/detection/status", headers=_auth(Role.VIEWER))
    assert r_st.status_code == 200
