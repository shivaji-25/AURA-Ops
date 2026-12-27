from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.api.deps import get_telemetry_service
from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import get_session_factory
from backend.app.main import create_app
from backend.app.services import TelemetryService


def _viewer_hdr() -> dict[str, str]:
    cfg = get_settings()
    tok = create_access_token(
        "m1-viewer",
        Role.VIEWER,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
        ttl_minutes=10,
    )
    return {"Authorization": f"Bearer {tok}"}


def test_overview_summary_and_activity_auth_and_mysql_parity():
    app = create_app()
    client = TestClient(app)
    hdr = _viewer_hdr()

    assert client.get("/api/v1/overview/summary").status_code == 401
    assert client.get("/api/v1/overview/activity").status_code == 401

    r_sum = client.get("/api/v1/overview/summary?window_minutes=60", headers=hdr)
    assert r_sum.status_code == 200
    s_body = r_sum.json()
    assert s_body["remediation"]["mode"] == "SIMULATION_ONLY"
    assert s_body["overall_health"] in ("HEALTHY", "DEGRADED", "CRITICAL", "UNKNOWN")
    assert s_body["services"]["total"] == 9
    assert "active_operational" in s_body["incidents"]
    assert "active_critical_operational" in s_body["incidents"]
    assert "active_test_artifacts" in s_body["incidents"]
    assert "active_critical_test_artifacts" in s_body["incidents"]
    assert isinstance(s_body.get("overall_health_reason"), str) and len(s_body["overall_health_reason"]) > 0
    assert "in_window" in s_body["anomalies"] and s_body["anomalies"]["window_minutes"] == 60
    assert {"backend", "mysql", "prometheus", "grafana", "loki", "tempo", "alloy", "otel-collector"} <= set(s_body["dependencies"].keys())

    r_act = client.get("/api/v1/overview/activity?limit=8", headers=hdr)
    assert r_act.status_code == 200
    a_body = r_act.json()
    assert len(a_body["active_incidents"]) <= 5
    assert len(a_body["recent_incidents"]) <= 8
    assert len(a_body["recent_anomalies"]) <= 8

    # Compare API aggregate totals directly against MySQL
    sess = get_session_factory()()
    try:
        db_inc_total = sess.execute(text("SELECT COUNT(*) FROM incidents")).scalar()
        db_anom_total = sess.execute(text("SELECT COUNT(*) FROM anomalies")).scalar()
        db_pend_apr = sess.execute(text("SELECT COUNT(*) FROM recovery_approvals WHERE status='PENDING'")).scalar()
        assert s_body["incidents"]["total"] == db_inc_total
        assert s_body["anomalies"]["total"] == db_anom_total
        assert s_body["approvals"]["pending"] == db_pend_apr
        assert a_body["totals"]["pending_approvals"] == db_pend_apr
    finally:
        sess.close()


def test_overview_metrics_loki_states_and_grafana_deeplink():
    app = create_app()
    hdr = _viewer_hdr()

    # Offline Loki/Prom/Tempo -> honest UNAVAILABLE, zero fabricated data, deep-linked Grafana URL
    offline_svc = TelemetryService(
        prometheus=PrometheusAdapter("http://127.0.0.1:19999", timeout_sec=0.5, max_retries=0),
        loki=LokiAdapter("http://127.0.0.1:19998", timeout_sec=0.5, max_retries=0),
        tempo=TempoAdapter("http://127.0.0.1:19997", timeout_sec=0.5, max_retries=0),
        grafana_url="http://127.0.0.1:19996",
    )
    app.dependency_overrides[get_telemetry_service] = lambda: offline_svc
    try:
        client = TestClient(app)
        r = client.get("/api/v1/telemetry/overview?service=booking-service&window_minutes=30", headers=hdr)
        assert r.status_code == 200
        body = r.json()
        assert body["loki_status"] == "UNAVAILABLE"
        assert body["prometheus_query_count"] == 0
        assert body["step_sec"] == 30
        assert "var-service=booking-service" in body["grafana_url"]
        assert "from=now-30m&to=now" in body["grafana_url"]
        assert body["service_matrix"]["booking-service"]["error_ratio_pct"] is None
    finally:
        app.dependency_overrides.clear()
