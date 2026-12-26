from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_session_factory
from backend.app.main import create_app


def _tok(role: Role, sub: str = "m4-test") -> dict[str, str]:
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


def test_module04_live_anomalies_analytics_timeline_export_and_rbac():
    app = create_app()
    client = TestClient(app)
    viewer_hdr = _tok(Role.VIEWER, "m4-viewer")
    op_hdr = _tok(Role.OPERATOR, "m4-op")

    # Auth enforcement -> 401
    assert client.get("/api/v1/anomalies").status_code == 401
    assert client.get("/api/v1/anomalies/analytics").status_code == 401
    assert client.get("/api/v1/anomalies/timeline").status_code == 401
    assert client.get("/api/v1/anomalies/export").status_code == 401

    # RBAC: VIEWER cannot run detection or train; OPERATOR cannot train -> 403
    assert client.post("/api/v1/detection/run", json={}, headers=viewer_hdr).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=viewer_hdr).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=op_hdr).status_code == 403

    # Analytics parity with live MySQL aura_ops.anomalies
    r_an = client.get("/api/v1/anomalies/analytics", headers=viewer_hdr)
    assert r_an.status_code == 200
    an = r_an.json()
    sess = get_session_factory()()
    try:
        db_total = sess.execute(text("SELECT COUNT(*) FROM anomalies")).scalar()
        db_behav = sess.execute(text("SELECT COUNT(*) FROM anomalies WHERE signal_type='BEHAVIORAL_ANOMALY'")).scalar()
        db_linked = sess.execute(text("SELECT COUNT(*) FROM anomalies WHERE incident_id IS NOT NULL")).scalar()
        assert an["total"] == db_total
        assert an["behavioral_count"] == db_behav
        assert an["linked_to_incidents"] == db_linked
    finally:
        sess.close()

    # Filtered list includes enriched service_name & supports algorithm/signal filters
    r_list = client.get("/api/v1/anomalies?signal_type=BEHAVIORAL_ANOMALY&limit=10", headers=viewer_hdr)
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["total"] == an["behavioral_count"]
    assert all(x["signal_type"] == "BEHAVIORAL_ANOMALY" for x in body["items"])
    if body["items"]:
        assert body["items"][0]["service_name"] is not None

    # Timeline endpoint (allowlisted validation + real Prometheus check)
    assert client.get("/api/v1/anomalies/timeline?service=evil&metric_key=http_latency_p95", headers=viewer_hdr).status_code == 400
    r_tl = client.get("/api/v1/anomalies/timeline?service=api-gateway&metric_key=http_latency_p95&window_minutes=30", headers=viewer_hdr)
    assert r_tl.status_code == 200
    tl = r_tl.json()
    assert tl["service"] == "api-gateway"
    assert "var-service=api-gateway" in tl["grafana_url"]

    # Details drawer payload
    first_id = client.get("/api/v1/anomalies?limit=1", headers=viewer_hdr).json()["items"][0]["anomaly_id"]
    r_det = client.get(f"/api/v1/anomalies/{first_id}/details", headers=viewer_hdr)
    assert r_det.status_code == 200
    det = r_det.json()
    assert det["anomaly"]["anomaly_id"] == first_id
    assert {"anomaly", "deviation", "grafana_url", "incident", "evidence", "rca", "logs", "traces"} <= set(det.keys())
    assert client.get("/api/v1/anomalies/999999/details", headers=viewer_hdr).status_code == 404

    # CSV export
    r_csv = client.get("/api/v1/anomalies/export?detector_name=ZSCORE", headers=viewer_hdr)
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "anomaly_id" in r_csv.text.splitlines()[0]
