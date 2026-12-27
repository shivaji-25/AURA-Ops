"""Live integration & cross-process RCA concurrency tests for Phase 7."""

from __future__ import annotations

import pathlib
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import create_app
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str = "phase7-inttest") -> dict[str, str]:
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


def test_live_cross_process_rca_concurrency_safe(live_client: TestClient) -> None:
    r_list = live_client.get("/api/v1/incidents?source=AUTO_DETECTED&limit=1", headers=_auth(Role.VIEWER))
    assert r_list.status_code == 200
    inc_id = r_list.json()["items"][0]["incident_id"]

    worker_code = (
        "from backend.app.database import get_session_factory;"
        "from backend.app.adapters import PrometheusAdapter, LokiAdapter, TempoAdapter;"
        "from backend.app.core.config import get_settings;"
        "from backend.app.core.security import Principal, Role;"
        "from backend.app.services import RcaService;"
        "cfg = get_settings();"
        "s = get_session_factory()();"
        "a, _ = RcaService(s, prometheus=PrometheusAdapter(cfg.prometheus_url), loki=LokiAdapter(cfg.loki_url), tempo=TempoAdapter(cfg.tempo_url)).run_analysis("
        f"{inc_id}, mode='ONLINE', max_hops=1, principal=Principal('proc-worker', Role.OPERATOR));"
        "print('OK', a.iteration_no); s.close()"
    )
    py = sys.executable
    p1 = subprocess.Popen([py, "-c", worker_code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    p2 = subprocess.Popen([py, "-c", worker_code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out1, err1 = p1.communicate(timeout=60)
    out2, err2 = p2.communicate(timeout=60)
    assert p1.returncode == 0, f"Process 1 failed: {err1}"
    assert p2.returncode == 0, f"Process 2 failed: {err2}"
    it1 = int(out1.strip().splitlines()[-1].split()[-1])
    it2 = int(out2.strip().splitlines()[-1].split()[-1])
    assert it1 != it2, f"Expected distinct serialized RCA iterations, got {it1} and {it2}"


def test_live_uncertainty_utilities_and_active_diagnostic_session() -> None:
    from backend.app.models import Incident

    with isolated_app_client() as (iso_client, session_factory):
        svcs = iso_client.get("/api/v1/services", headers=_auth(Role.VIEWER)).json()["items"]
        svc_id = next(s["service_id"] for s in svcs if s["name"] == "catalog-service")
        with session_factory() as db:
            inc = Incident(
                incident_key="AUTO-ISO-P7-SEED",
                title="Isolated Phase 7 AUTO_DETECTED Seed",
                severity="HIGH",
                status="OPEN",
                primary_service_id=svc_id,
                source="AUTO_DETECTED",
                is_baseline_known=False,
            )
            db.add(inc)
            db.commit()
            inc_id = inc.incident_id

        # Ensure RCA exists
        r_rca = iso_client.post(f"/api/v1/rca/analyze/{inc_id}", json={"max_hops": 1}, headers=_auth(Role.OPERATOR))
        assert r_rca.status_code == 200

        # Read-only uncertainty & utilities
        r_unc = iso_client.get(f"/api/v1/diagnostics/incidents/{inc_id}/uncertainty", headers=_auth(Role.VIEWER))
        assert r_unc.status_code == 200
        assert abs(sum(r_unc.json()["beliefs"].values()) - 1.0) < 1e-4

        r_util = iso_client.get(f"/api/v1/diagnostics/incidents/{inc_id}/utilities", headers=_auth(Role.VIEWER))
        assert r_util.status_code == 200
        assert r_util.json()["likelihood_provenance"] == "EXPERT_PRIOR"
        assert len(r_util.json()["probes"]) >= 1

        # Run bounded live Uncertainty-Guided session (max 2 probes) against real telemetry
        r_run = iso_client.post(
            f"/api/v1/diagnostics/incidents/{inc_id}/run",
            json={"strategy": "IG_OVER_COST", "max_probes": 2, "max_cost_budget": 5.0},
            headers=_auth(Role.OPERATOR),
        )
        assert r_run.status_code == 200
        sess = r_run.json()["session"]
        execs = r_run.json()["executions"]
        assert sess["status"] == "COMPLETED"
        assert sess["probes_executed"] == len(execs)
        assert sess["stopping_reason"] is not None

        # Fetch persisted session back & verify isolated audit chain
        r_get = iso_client.get(f"/api/v1/diagnostics/sessions/{sess['session_id']}", headers=_auth(Role.VIEWER))
        assert r_get.status_code == 200
        assert r_get.json()["session"]["session_id"] == sess["session_id"]

        r_chain = iso_client.get("/api/v1/audit/verify-chain", headers=_auth(Role.ADMIN))
        assert r_chain.status_code == 200
        assert r_chain.json()["intact"] is True
