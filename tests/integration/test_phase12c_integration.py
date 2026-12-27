"""Live integration tests for Phase 12C behavioral RCA, diagnostics, scheduler & isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_session_factory
from backend.app.diagnostics import ProbeExecStatus, ProbeOutcome, ProbeRegistry, ReadOnlyProbeExecutor
from backend.app.invariants import BusinessEvidenceCollector
from backend.app.models import InvariantEvaluation
from backend.app.services import AuditService
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str = "phase12c-inttest") -> dict[str, str]:
    cfg = get_settings()
    tok = create_access_token(
        sub, role, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def live_env():
    with isolated_app_client() as (client, session_factory):
        yield client, session_factory


@pytest.fixture(scope="module")
def live_client(live_env) -> TestClient:
    return live_env[0]


def test_live_phase12c_probes_scheduler_services_and_isolation(live_client: TestClient) -> None:
    # 1. Confirm aura_ops_app STILL has zero CineBook schema privileges (including razorpay_config!)
    with get_session_factory()() as db:
        for table in ("cinebook_booking.booking", "cinebook_payment.razorpay_config", "cinebook_auth.otp_store"):
            with pytest.raises(OperationalError):
                db.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))

    # 2. Probes API surfaces 6 operational + 3 behavioral read-only probes
    r_probes = live_client.get("/api/v1/diagnostics/probes", headers=_auth(Role.VIEWER))
    assert r_probes.status_code == 200
    assert r_probes.json()["operational_count"] == 6
    assert r_probes.json()["behavioral_count"] == 3

    # 3. Scheduler status API responds cleanly
    r_sched = live_client.get("/api/v1/invariants/scheduler/status", headers=_auth(Role.VIEWER))
    assert r_sched.status_code == 200
    assert "running" in r_sched.json()

    # 4. Services without dedicated exporters MUST stay UNKNOWN (never falsely UP)
    r_svcs = live_client.get("/api/v1/services", headers=_auth(Role.VIEWER))
    assert r_svcs.status_code == 200
    by_name = {s["name"]: s["health_status"] for s in r_svcs.json()["items"]}
    assert by_name["frontend"] == "UNKNOWN"
    assert by_name["mysql-db"] == "UNKNOWN"

    # 5. Live INV-06 behavioral diagnostic probe executes safely (read-only HTTP 404)
    cfg = get_settings()
    prom = PrometheusAdapter(cfg.prometheus_url, timeout_sec=cfg.telemetry_timeout_sec)
    loki = LokiAdapter(cfg.loki_url, timeout_sec=cfg.telemetry_timeout_sec)
    tempo = TempoAdapter(cfg.tempo_url, timeout_sec=cfg.telemetry_timeout_sec)
    collector = BusinessEvidenceCollector(gateway_base_url=cfg.invariant_gateway_url, prometheus=prom)
    probe = ProbeRegistry.with_behavioral_probes().get("probe_gateway_internal_block")
    assert probe is not None
    outcome = ReadOnlyProbeExecutor(
        prometheus=prom, loki=loki, tempo=tempo, evidence_collector=collector
    ).execute(probe, target_service="api-gateway")
    assert outcome.exec_status == ProbeExecStatus.SUCCESS
    assert outcome.outcome_label == ProbeOutcome.NORMAL
    assert "LIKELIHOOD_UNAVAILABLE" in outcome.summary_redacted


def test_live_phase12c_rca_consumes_real_invariant_evaluations(live_env) -> None:
    live_client, iso_session_factory = live_env
    # Seed a FAILED INV-01 fixture evaluation inside the isolated test DB
    r_seed = live_client.post(
        "/api/v1/invariants/INV-01/evaluate",
        json={
            "workflow_ref": "BK-ISO-P12C-SEED",
            "http_status": 200,
            "infrastructure_status": "NORMAL",
            "source_type": "FIXTURE",
            "data": {
                "booking_confirmed": True,
                "booking_record_exists": False,
                "seat_lock_consistent": False,
                "seat_locks": [(999, "Z1")],
            },
        },
        headers=_auth(Role.OPERATOR),
    )
    assert r_seed.status_code == 200 and r_seed.json()["status"] == "FAILED"
    with iso_session_factory() as db:
        ev = (
            db.query(InvariantEvaluation)
            .filter(InvariantEvaluation.status == "FAILED", InvariantEvaluation.incident_id.isnot(None))
            .order_by(InvariantEvaluation.evaluation_id.desc())
            .first()
        )
    assert ev is not None, "Expected at least one FAILED invariant evaluation linked to an incident."
    inc_id = ev.incident_id

    r_rca = live_client.post(f"/api/v1/rca/analyze/{inc_id}", json={}, headers=_auth(Role.OPERATOR))
    assert r_rca.status_code == 200
    body = r_rca.json()
    assert body["analysis"]["ranking_version"] == "ranker-v1.1"
    assert "baseline_comparison_ranker_v1" in body["analysis"]["explanation_json"]
    assert any(
        any(e.get("evidence_type") == "INVARIANT" and e.get("is_symptom_only") is True for e in c["supporting_evidence_json"])
        for c in body["candidates"]
    )

    # Utilities enforce RBAC (VIEWER -> INSUFFICIENT_PERMISSION) and preserve LIKELIHOOD_UNAVAILABLE for OPERATOR
    r_util_v = live_client.get(f"/api/v1/diagnostics/incidents/{inc_id}/utilities", headers=_auth(Role.VIEWER))
    assert r_util_v.status_code == 200
    assert {p["probe_code"]: p for p in r_util_v.json()["probes"]}["probe_gateway_internal_block"]["exclusion_reason"] == "INSUFFICIENT_PERMISSION"

    r_util = live_client.get(f"/api/v1/diagnostics/incidents/{inc_id}/utilities", headers=_auth(Role.OPERATOR))
    assert r_util.status_code == 200
    by_code = {p["probe_code"]: p for p in r_util.json()["probes"]}
    assert by_code["probe_gateway_internal_block"]["exclusion_reason"] == "LIKELIHOOD_UNAVAILABLE"
    assert by_code["probe_gateway_internal_block"]["expected_information_gain"] is None

    # Isolated audit hash chain stays intact
    with iso_session_factory() as db:
        ok, _, broken_id = AuditService(db).verify_chain()
        assert ok is True and broken_id is None
