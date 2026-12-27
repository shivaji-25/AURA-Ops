"""Live integration tests for AURA-Ops Phase 4 against MySQL aura_ops, Prometheus, Loki, Tempo, and MyCineBook."""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_engine
from tests.integration._isolated_db import isolated_app_client


def _auth_header(role: Role, subject: str = "phase4-inttest") -> dict[str, str]:
    cfg = get_settings()
    token = create_access_token(
        subject,
        role,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def live_client() -> TestClient:
    # Isolated SQLite aura_ops DB + background health monitor disabled so Prometheus-only
    # POST /services/sync never races RealtimeHealthMonitor HTTP probes; telemetry & MySQL
    # privilege isolation checks remain 100% live read-only.
    with isolated_app_client() as (client, _):
        yield client


def test_live_health_and_least_privilege_mysql(live_client: TestClient) -> None:
    r = live_client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["dependencies"]["mysql"] == "ok"
    assert body["dependencies"]["prometheus"] == "ok"
    assert body["dependencies"]["loki"] == "ok"
    assert body["dependencies"]["tempo"] == "ok"
    assert body["status"] == "ok"

    # Verify least-privilege DB isolation: aura_ops_app MUST NOT read cinebook_* or mutate audit_events.
    engine = get_engine()
    with engine.connect() as conn:
        with pytest.raises((OperationalError, ProgrammingError)):
            conn.execute(text("SELECT 1 FROM cinebook_auth.customer LIMIT 1"))
        with pytest.raises((OperationalError, ProgrammingError)):
            conn.execute(text("DELETE FROM aura_ops.audit_events WHERE audit_id = -1"))


def test_live_full_telemetry_to_incident_persistence_workflow(live_client: TestClient) -> None:
    # 1. Generate real CineBook request
    with urllib.request.urlopen("http://localhost:8080/api/catalog/theaters", timeout=10) as resp:
        assert resp.status == 200

    # 2. Sync service registry and verify all 9 components persisted
    r_sync = live_client.post("/api/v1/services/sync", headers=_auth_header(Role.ADMIN))
    assert r_sync.status_code == 200
    assert r_sync.json()["total"] == 9
    assert r_sync.json()["health_source_available"] is True

    svcs = live_client.get("/api/v1/services", headers=_auth_header(Role.VIEWER)).json()["items"]
    by_name = {s["name"]: s for s in svcs}
    assert by_name["catalog-service"]["health_status"] == "UP"
    assert by_name["frontend"]["health_status"] == "UNKNOWN"
    assert by_name["mysql-db"]["health_status"] == "UNKNOWN"

    # 3. Retrieve real Prometheus metrics (bounded poll in case a scrape is in flight)
    metric_sig = None
    for _ in range(4):
        r_met = live_client.get(
            "/api/v1/telemetry/metrics",
            params={"service": "catalog-service", "metric_key": "http_requests_total"},
            headers=_auth_header(Role.VIEWER),
        )
        assert r_met.status_code == 200
        assert r_met.json()["source_available"] is True
        metric_sig = r_met.json()["signals"][0]
        if metric_sig["data_quality_status"] == "VALID":
            break
        import time

        time.sleep(5)
    assert metric_sig is not None
    assert metric_sig["data_quality_status"] == "VALID"
    assert float(metric_sig["metric_value"]) > 0

    # 4. Retrieve real Loki logs
    # Note: MyCineBook Spring Boot emits DispatcherServlet INFO logs on first request
    # after boot (not per subsequent HTTP 200). Use a bounded 24h container-uptime window
    # so this test stays deterministic when containers have run longer than 1 hour.
    end_utc = datetime.now(timezone.utc)
    r_log = live_client.get(
        "/api/v1/telemetry/logs",
        params={
            "service": "catalog-service",
            "start_utc": (end_utc - timedelta(hours=24)).isoformat(),
            "end_utc": end_utc.isoformat(),
            "limit": 10,
        },
        headers=_auth_header(Role.VIEWER),
    )
    assert r_log.status_code == 200
    assert r_log.json()["source_available"] is True
    assert len(r_log.json()["signals"]) >= 1

    # 5. Retrieve real Tempo distributed traces
    r_tr = live_client.get(
        "/api/v1/telemetry/traces",
        params={"service": "catalog-service", "limit": 5},
        headers=_auth_header(Role.VIEWER),
    )
    assert r_tr.status_code == 200
    assert r_tr.json()["source_available"] is True
    assert len(r_tr.json()["traces"]) >= 1
    sample_trace_id = r_tr.json()["traces"][0]["traceID"]

    r_td = live_client.get(
        "/api/v1/telemetry/traces",
        params={"trace_id": sample_trace_id},
        headers=_auth_header(Role.VIEWER),
    )
    assert r_td.status_code == 200
    trace_detail = r_td.json()["trace_detail"]
    assert trace_detail["span_count"] >= 1

    # 6. Create clearly labeled MANUAL_TEST incident and associate real telemetry evidence
    r_inc = live_client.post(
        "/api/v1/incidents",
        json={
            "title": "Phase 4 Live Telemetry Integration Test",
            "description": "Created by pytest to verify real telemetry -> evidence -> MySQL persistence.",
            "severity": "LOW",
            "primary_service_id": by_name["catalog-service"]["service_id"],
            "source": "MANUAL_TEST",
            "run_id": "phase4-integration",
        },
        headers=_auth_header(Role.OPERATOR),
    )
    assert r_inc.status_code == 201
    inc_id = r_inc.json()["incident_id"]

    r_ev_m = live_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        json={
            "service_name": "catalog-service",
            "source_type": "METRIC",
            "external_system": "PROMETHEUS",
            "external_ref": metric_sig["external_ref"],
            "summary": metric_sig["summary_redacted"],
            "metric_name": metric_sig["metric_name"],
            "metric_value": metric_sig["metric_value"],
            "unit": metric_sig["unit"],
            "observed_at": metric_sig["observed_at"],
        },
        headers=_auth_header(Role.OPERATOR),
    )
    assert r_ev_m.status_code == 201

    r_ev_t = live_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        json={
            "service_name": "catalog-service",
            "source_type": "TRACE",
            "external_system": "TEMPO",
            "external_ref": trace_detail["signal"]["external_ref"],
            "summary": trace_detail["signal"]["summary_redacted"],
            "metric_name": "trace_duration_ms",
            "metric_value": trace_detail["signal"]["metric_value"],
            "unit": "ms",
            "trace_id": sample_trace_id,
            "observed_at": trace_detail["signal"]["observed_at"],
        },
        headers=_auth_header(Role.OPERATOR),
    )
    assert r_ev_t.status_code == 201

    # 7. Retrieve linked evidence and verify audit hash chain against live MySQL
    r_list_ev = live_client.get(f"/api/v1/incidents/{inc_id}/evidence", headers=_auth_header(Role.VIEWER))
    assert r_list_ev.status_code == 200
    assert r_list_ev.json()["total"] == 2

    r_chain = live_client.get("/api/v1/audit/verify-chain", headers=_auth_header(Role.ADMIN))
    assert r_chain.status_code == 200
    assert r_chain.json()["intact"] is True
    assert r_chain.json()["checked_count"] >= 3
