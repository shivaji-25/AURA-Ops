from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import (
    get_db,
    get_loki_adapter,
    get_prometheus_adapter,
    get_tempo_adapter,
)
from backend.app.core.config import get_settings
from backend.app.core.passwords import hash_password
from backend.app.core.security import Role, create_access_token
from backend.app.database import Base
from backend.app.invariants import BusinessObservation
from backend.app.main import create_app
from backend.app.models.user import AuraOpsUser
from backend.app.normalization import normalize_metric_sample
from backend.app.services import (
    AuditService,
    DetectionScheduler,
    InvariantScheduler,
    ServiceRegistryService,
)


class _StubPrometheus:
    def health_check(self) -> bool:
        return True

    def get_targets_health(self) -> dict[str, str]:
        return {
            "api-gateway": "UP",
            "auth-service": "UP",
            "catalog-service": "UP",
            "booking-service": "UP",
            "payment-service": "UP",
            "notification-service": "UP",
            "admin-service": "UP",
        }

    def query_instant(self, service: str, metric_key: str):
        val = "1" if metric_key == "service_up" else "0.1"
        return normalize_metric_sample(
            service_name=service,
            metric_name=metric_key,
            unit="unit",
            raw_value=val,
            observed_at=datetime.now(timezone.utc),
            external_ref=f"prom://{service}/{metric_key}",
            source_available=True,
        )

    def query_instant_all_services(self, metric_key: str) -> dict[str, float | None]:
        return {"api-gateway": 0.1, "catalog-service": 0.1}

    def query_range(self, service: str, metric_key: str, *, start_utc, end_utc, step_sec: int = 15):
        now = datetime.now(timezone.utc)
        return [
            normalize_metric_sample(
                service_name=service,
                metric_name=metric_key,
                unit="unit",
                raw_value=str(0.1 + (i % 3) * 0.01),
                observed_at=now,
                external_ref=f"prom://{service}/{metric_key}",
                source_available=True,
            )
            for i in range(5)
        ]


class _StubLoki:
    def health_check(self) -> bool:
        return True

    def query_logs(self, *args, **kwargs):
        return []


class _StubTempo:
    def health_check(self) -> bool:
        return True

    def search_traces(self, *args, **kwargs):
        return []


def _hdr(subject: str, role: Role) -> dict[str, str]:
    s = get_settings()
    tok = create_access_token(
        subject,
        role,
        secret=s.aura_jwt_secret,
        issuer=s.aura_jwt_issuer,
        audience=s.aura_jwt_audience,
        ttl_minutes=15,
    )
    return {"Authorization": f"Bearer {tok}"}


def _build_isolated_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    # Seed users & services inside isolated SQLite DB only (zero live MySQL writes)
    with SessionLocal() as db:
        db.add(
            AuraOpsUser(
                username="iso-admin",
                email="iso-admin@example.com",
                password_hash=hash_password("StrongPass123!"),
                role="ADMIN",
                is_active=True,
                created_by="test",
            )
        )
        db.commit()
        ServiceRegistryService(db, prometheus=_StubPrometheus()).sync_registry(refresh_health=True)

    app = create_app()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_prometheus_adapter] = lambda: _StubPrometheus()
    app.dependency_overrides[get_loki_adapter] = lambda: _StubLoki()
    app.dependency_overrides[get_tempo_adapter] = lambda: _StubTempo()
    return TestClient(app), SessionLocal


def test_all_22_write_endpoints_isolated_lifecycle_and_rbac(monkeypatch: pytest.MonkeyPatch) -> None:
    # Stub read-only live HTTP collector inside invariants so isolated test makes zero external HTTP calls
    from backend.app.invariants import evidence_collector as ec_mod

    def _stub_collect(self, inv):
        now = datetime.now(timezone.utc)
        if inv.invariant_code == "INV-06":
            return BusinessObservation(
                "INV-06", "api-gateway", inv.workflow, "gw", now,
                {"gateway_internal_http_status": 404}, "LIVE_API", "stub://inv06", 404, "NORMAL",
            )
        return BusinessObservation(
            inv.invariant_code, inv.primary_service, inv.workflow, None, now,
            {}, "RO_DB_VIEW", f"ro_db://v_{inv.invariant_code.lower()}#empty", None, "NORMAL",
        )

    monkeypatch.setattr(ec_mod.BusinessEvidenceCollector, "collect", _stub_collect)

    client, SessionLocal = _build_isolated_env()
    h_adm = _hdr("iso-admin", Role.ADMIN)
    h_op = _hdr("iso-op", Role.OPERATOR)
    h_app = _hdr("iso-approver", Role.APPROVER)
    h_view = _hdr("iso-viewer", Role.VIEWER)

    # 1-2. Auth: POST /auth/login & POST /auth/logout
    r_login = client.post("/api/v1/auth/login", json={"identifier": "iso-admin", "password": "StrongPass123!"})
    assert r_login.status_code == 200
    csrf = r_login.json()["csrf_token"]
    r_logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert r_logout.status_code == 200

    # 3-4. Users: POST /users & PATCH /users/{id}
    assert client.post("/api/v1/users", json={}, headers=h_view).status_code == 403
    r_u = client.post(
        "/api/v1/users",
        json={"username": "iso-op2", "email": "iso-op2@example.com", "password": "StrongPass123!", "role": "OPERATOR"},
        headers=h_adm,
    )
    assert r_u.status_code == 201
    uid = r_u.json()["user_id"]
    r_up = client.patch(f"/api/v1/users/{uid}", json={"role": "APPROVER", "is_active": True}, headers=h_adm)
    assert r_up.status_code == 200 and r_up.json()["role"] == "APPROVER"

    # 5-6. Services: POST /services/sync & PATCH /services/{id}
    assert client.post("/api/v1/services/sync", headers=h_view).status_code == 403
    r_sync = client.post("/api/v1/services/sync", headers=h_adm)
    assert r_sync.status_code == 200
    svc_id = client.get("/api/v1/services", headers=h_view).json()["items"][0]["service_id"]
    r_sp = client.patch(f"/api/v1/services/{svc_id}", json={"criticality_tier": "CRITICAL"}, headers=h_adm)
    assert r_sp.status_code == 200 and r_sp.json()["criticality_tier"] == "CRITICAL"

    # 7-10. Incidents & Evidence: POST /incidents, PATCH /incidents/{id}, PATCH /status, POST /evidence, POST /incidents/{id}/evidence
    r_inc = client.post(
        "/api/v1/incidents",
        json={"title": "Isolated test latency spike", "severity": "HIGH", "primary_service_id": svc_id, "source": "MANUAL_TEST"},
        headers=h_op,
    )
    assert r_inc.status_code == 201
    inc_id = r_inc.json()["incident_id"]
    assert client.patch(f"/api/v1/incidents/{inc_id}", json={"title": "Isolated updated title"}, headers=h_op).status_code == 200
    assert client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        json={"target_status": "INVESTIGATING", "rationale": "Isolated test triage"},
        headers=h_op,
    ).status_code == 200
    assert client.post(
        "/api/v1/evidence",
        json={"incident_id": inc_id, "service_name": "api-gateway", "source_type": "METRIC", "external_system": "PROMETHEUS", "summary": "Isolated metric note", "metric_name": "http_latency_p95", "metric_value": 1.2, "unit": "s"},
        headers=h_op,
    ).status_code == 201
    assert client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        json={"source_type": "LOG", "external_system": "LOKI", "summary": "Isolated log note"},
        headers=h_op,
    ).status_code == 201

    # 11-12. Detection: POST /detection/train & POST /detection/run
    assert client.post("/api/v1/detection/train", json={}, headers=h_view).status_code == 403
    assert client.post("/api/v1/detection/train", json={"service_names": ["api-gateway"], "window_minutes": 15}, headers=h_adm).status_code == 200
    assert client.post("/api/v1/detection/run", json={"service_names": ["api-gateway"], "window_minutes": 15}, headers=h_op).status_code == 200

    # 13. RCA: POST /rca/analyze/{incident_id}
    r_rca = client.post(f"/api/v1/rca/analyze/{inc_id}", json={"pre_minutes": 5, "incident_minutes": 5, "post_minutes": 5}, headers=h_op)
    assert r_rca.status_code == 200

    # 14-15. Diagnostics: POST /evaluate (dry run) & POST /run
    assert client.post(f"/api/v1/diagnostics/incidents/{inc_id}/evaluate", json={}, headers=h_op).status_code == 200
    assert client.post(f"/api/v1/diagnostics/incidents/{inc_id}/run", json={"max_probes": 1}, headers=h_op).status_code == 200

    # 16-17. Invariants: POST /invariants/evaluate-all & POST /invariants/{code}/evaluate
    assert client.post("/api/v1/invariants/evaluate-all", headers=h_op).status_code == 200
    r_inv = client.post("/api/v1/invariants/INV-06/evaluate", headers=h_op)
    assert r_inv.status_code == 200 and r_inv.json()["status"] == "PASSED"

    # 18-22. Remediation, Approvals & Simulation: recommend, approve, simulate, reject
    r_rec1 = client.post(
        f"/api/v1/remediation/recommend/{inc_id}",
        json={
            "target_service": "catalog-service",
            "top_cause_category": "SERVICE_UNAVAILABLE",
            "evidence_coverage": 0.75,
            "normalized_entropy": 0.45,
        },
        headers=h_op,
    )
    assert r_rec1.status_code == 200
    rec_id = r_rec1.json()["recommendation"]["action_id"]
    appr_id = r_rec1.json()["approval"]["approval_id"]
    # SoD: same operator cannot self-approve!
    assert client.post(f"/api/v1/approvals/{appr_id}/approve", json={"rationale": "self"}, headers=h_op).status_code == 403
    assert client.post(f"/api/v1/approvals/{appr_id}/approve", json={"rationale": "isolated review ok"}, headers=h_app).status_code == 200
    r_sim = client.post(f"/api/v1/remediation/simulate/{rec_id}", json={"idempotency_key": "iso-sim-key-0001"}, headers=h_op)
    assert r_sim.status_code == 200, r_sim.text
    assert r_sim.json()["execution"]["execution_mode"] == "SIMULATION_ONLY"
    assert r_sim.json()["verification"]["observation_kind"] == "SIMULATED_VERIFICATION"

    r_inc2 = client.post(
        "/api/v1/incidents",
        json={"title": "Isolated reject test", "severity": "HIGH", "primary_service_id": svc_id, "source": "MANUAL_TEST"},
        headers=h_op,
    )
    inc2_id = r_inc2.json()["incident_id"]
    assert client.post(f"/api/v1/rca/analyze/{inc2_id}", json={"pre_minutes": 5, "incident_minutes": 5, "post_minutes": 5}, headers=h_op).status_code == 200
    r_rec2 = client.post(
        f"/api/v1/remediation/recommend/{inc2_id}",
        json={
            "target_service": "catalog-service",
            "top_cause_category": "SERVICE_UNAVAILABLE",
            "evidence_coverage": 0.75,
            "normalized_entropy": 0.45,
        },
        headers=h_op,
    )
    assert r_rec2.status_code == 200
    appr2_id = r_rec2.json()["approval"]["approval_id"]
    r_rej = client.post(f"/api/v1/approvals/{appr2_id}/reject", json={"rationale": "isolated reject check"}, headers=h_app)
    assert r_rej.status_code == 200 and r_rej.json()["status"] == "REJECTED"

    # Verify isolated audit hash chain remained 100% intact across all 22 write endpoints!
    with SessionLocal() as db:
        ok, count, broken = AuditService(db).verify_chain()
        assert ok is True and count >= 10 and broken is None


def test_detection_and_invariant_schedulers_run_and_stop_cleanly() -> None:
    calls = {"det": 0, "inv": 0}

    def _det_cycle():
        calls["det"] += 1
        return {"detected": 0}

    def _inv_cycle():
        calls["inv"] += 1
        return {"evaluated": 0}

    async def _run():
        det = DetectionScheduler(interval_sec=60, cycle_fn=_det_cycle)
        inv = InvariantScheduler(interval_sec=60, enabled=True, timeout_sec=5.0, cycle_fn=_inv_cycle)
        await det.start()
        await inv.start()
        await asyncio.sleep(0.15)
        st_det = det.status()
        st_inv = inv.status()
        await det.stop()
        await inv.stop()
        return st_det, st_inv, det.running, inv.running

    st_det, st_inv, det_running, inv_running = asyncio.run(_run())
    assert calls["det"] >= 1 and st_det["cycles_completed"] >= 1 and det_running is False
    assert calls["inv"] >= 1 and st_inv["cycles_completed"] >= 1 and inv_running is False
