from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_db, get_session_factory
from backend.app.database.base import Base
from backend.app.main import create_app
from backend.app.models import AuditEvent, EvidenceReference, Incident, Service
from backend.app.services.incident_service import IncidentService
from backend.app.services.service_registry import VERIFIED_CINEBOOK_SERVICES


def _tok(role: Role, sub: str = "im-test") -> dict[str, str]:
    cfg = get_settings()
    t = create_access_token(
        sub,
        role,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
        ttl_minutes=10,
    )
    return {"Authorization": f"Bearer {t}"}


def _make_isolated_app():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    s = factory()
    for spec in VERIFIED_CINEBOOK_SERVICES:
        s.add(
            Service(
                name=spec["name"],
                service_type=spec["service_type"],
                port=spec["port"],
                gateway_route=spec.get("gateway_route"),
                is_internal_only=spec.get("is_internal_only", False),
                criticality_tier=spec.get("criticality_tier", "MEDIUM"),
                dependency_names=spec.get("dependency_names", []),
                telemetry_sources=spec.get("telemetry_sources", {}),
                health_status="UP",
            )
        )
    s.commit()
    s.close()

    app = create_app()

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return app, factory


def test_im_live_mysql_parity_and_rbac():
    app = create_app()
    client = TestClient(app)
    viewer_hdr = _tok(Role.VIEWER, "im-viewer")

    # IM-19: unauthenticated -> 401
    assert client.get("/api/v1/incidents").status_code == 401
    assert client.get("/api/v1/incidents/summary").status_code == 401
    assert client.get("/api/v1/incidents/export").status_code == 401

    # IM-20: VIEWER cannot create or transition incidents -> 403
    assert client.post("/api/v1/incidents", json={"title": "Blocked write", "severity": "LOW"}, headers=viewer_hdr).status_code == 403
    assert client.patch("/api/v1/incidents/1/status", json={"target_status": "INVESTIGATING", "rationale": "nope"}, headers=viewer_hdr).status_code == 403

    # IM-01 & IM-02: DB count matches summary & list total (non-truncated!)
    r_sum = client.get("/api/v1/incidents/summary", headers=viewer_hdr)
    assert r_sum.status_code == 200
    s_body = r_sum.json()
    r_list = client.get("/api/v1/incidents?limit=10", headers=viewer_hdr)
    assert r_list.status_code == 200
    l_body = r_list.json()
    assert len(l_body["items"]) <= 10
    assert l_body["total"] == s_body["total"]

    sess = get_session_factory()()
    try:
        db_total = sess.execute(text("SELECT COUNT(*) FROM incidents")).scalar()
        assert s_body["total"] == db_total
    finally:
        sess.close()

    # Check live enriched fields on first row
    first = l_body["items"][0]
    assert {"service_name", "category", "duration_seconds", "evidence_count", "has_rca"} <= set(first.keys())

    # Check live details, timeline, and on-demand telemetry endpoints for real incident
    r_det = client.get(f"/api/v1/incidents/{first['incident_id']}/details", headers=viewer_hdr)
    assert r_det.status_code == 200
    det = r_det.json()
    assert det["incident"]["incident_id"] == first["incident_id"]
    assert {"timeline", "anomalies", "evidence", "rca_analyses", "diagnostic_sessions", "invariant_evaluations", "recommendations", "verifications", "audit_events"} <= set(det.keys())

    assert client.get(f"/api/v1/incidents/{first['incident_id']}/telemetry").status_code == 401
    r_tel = client.get(f"/api/v1/incidents/{first['incident_id']}/telemetry", headers=viewer_hdr)
    assert r_tel.status_code == 200
    tel = r_tel.json()
    assert {"metrics", "logs", "traces", "grafana_links"} <= set(tel.keys())
    assert "aura-loki" in tel["grafana_links"]["loki_explore"]
    assert "aura-tempo" in tel["grafana_links"]["tempo_explore"]


def test_im_isolated_filters_lifecycle_reopen_export_and_empty_state():
    app, factory = _make_isolated_app()
    client = TestClient(app)
    viewer_hdr = _tok(Role.VIEWER, "im-v")
    op_hdr = _tok(Role.OPERATOR, "im-op")

    # IM-28: Empty DB displays honest zeros / N/A MTTR
    empty_sum = client.get("/api/v1/incidents/summary", headers=viewer_hdr).json()
    assert empty_sum["total"] == 0 and empty_sum["mttr_seconds"] is None
    assert client.get("/api/v1/incidents", headers=viewer_hdr).json()["items"] == []

    # Create incidents with diverse services, severities, formula-injection title, and dates
    s = factory()
    gw_id = s.query(Service).filter(Service.name == "api-gateway").one().service_id
    bk_id = s.query(Service).filter(Service.name == "booking-service").one().service_id
    s.close()

    r1 = client.post(
        "/api/v1/incidents",
        json={"title": "=CMD('calc') Gateway outage", "severity": "CRITICAL", "primary_service_id": gw_id, "source": "MANUAL_OPERATOR"},
        headers=op_hdr,
    )
    assert r1.status_code == 201
    inc1_id = r1.json()["incident_id"]

    r2 = client.post(
        "/api/v1/incidents",
        json={"title": "Booking latency spike", "severity": "HIGH", "primary_service_id": bk_id, "source": "MANUAL_TEST"},
        headers=op_hdr,
    )
    assert r2.status_code == 201
    inc2_id = r2.json()["incident_id"]

    # IM-08: Invalid transition OPEN -> RESOLVED rejected (409)
    assert client.patch(
        f"/api/v1/incidents/{inc1_id}/status",
        json={"target_status": "RESOLVED", "rationale": "skip investigating"},
        headers=op_hdr,
    ).status_code == 409

    # Valid lifecycle OPEN -> INVESTIGATING -> RESOLVED -> reopen INVESTIGATING (IM-30)
    assert client.patch(f"/api/v1/incidents/{inc1_id}/status", json={"target_status": "INVESTIGATING", "rationale": "checking logs"}, headers=op_hdr).status_code == 200
    assert client.patch(f"/api/v1/incidents/{inc1_id}/status", json={"target_status": "RESOLVED", "rationale": "recovered"}, headers=op_hdr).status_code == 200
    resolved_sum = client.get("/api/v1/incidents/summary", headers=viewer_hdr).json()
    assert resolved_sum["resolved"] == 1 and resolved_sum["mttr_seconds"] is not None

    r_reopen = client.patch(f"/api/v1/incidents/{inc1_id}/status", json={"target_status": "INVESTIGATING", "rationale": "recurred"}, headers=op_hdr)
    assert r_reopen.status_code == 200
    assert r_reopen.json()["resolved_at"] is None

    # IM-09, IM-10, IM-11, IM-12, IM-27: severity, service, source, search, date-range, pagination
    assert client.get("/api/v1/incidents?severity=CRITICAL", headers=viewer_hdr).json()["total"] == 1
    assert client.get(f"/api/v1/incidents?primary_service_id={bk_id}", headers=viewer_hdr).json()["total"] == 1
    assert client.get("/api/v1/incidents?source=MANUAL_TEST", headers=viewer_hdr).json()["total"] == 1
    assert client.get("/api/v1/incidents?q=latency", headers=viewer_hdr).json()["total"] == 1
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    assert client.get("/api/v1/incidents", params={"start_utc": future}, headers=viewer_hdr).json()["total"] == 0
    assert len(client.get("/api/v1/incidents?limit=1&offset=0", headers=viewer_hdr).json()["items"]) == 1

    # IM-13: Attach & retrieve evidence on inc1
    r_ev = client.post(
        f"/api/v1/incidents/{inc1_id}/evidence",
        json={
            "source_type": "LOG",
            "external_system": "LOKI",
            "external_ref": "loki://test",
            "summary": "Gateway 502 spike",
            "observed_at": datetime.now(timezone.utc).isoformat(),
        },
        headers=op_hdr,
    )
    assert r_ev.status_code == 201
    det = client.get(f"/api/v1/incidents/{inc1_id}/details", headers=viewer_hdr).json()
    assert det["incident"]["evidence_count"] == 1
    assert len(det["evidence"]) == 1
    assert len(det["timeline"]) >= 4

    # CSV export neutralizes formula injection
    r_csv = client.get("/api/v1/incidents/export?severity=CRITICAL", headers=viewer_hdr)
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "'=CMD('calc')" in r_csv.text

    # IM-26: Audit & simulated recovery note preserved; real incident never auto-closed by simulation
    assert client.get(f"/api/v1/incidents/{inc2_id}", headers=viewer_hdr).json()["status"] == "OPEN"

    # operational_only=true excludes MANUAL_TEST/SIMULATED/FIXTURE while preserving DB records
    op_list = client.get("/api/v1/incidents?operational_only=true", headers=viewer_hdr).json()
    assert op_list["total"] == 1
    assert [i["incident_id"] for i in op_list["items"]] == [inc1_id]
    assert client.get("/api/v1/incidents/summary?operational_only=true", headers=viewer_hdr).json()["total"] == 1
    op_csv = client.get("/api/v1/incidents/export?operational_only=true", headers=viewer_hdr).text
    assert "MANUAL_TEST" not in op_csv
    assert client.get("/api/v1/incidents", headers=viewer_hdr).json()["total"] == 2
