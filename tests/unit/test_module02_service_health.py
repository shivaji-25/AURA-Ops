from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import create_app
from backend.app.services.service_health_engine import evaluate_service_health


def test_service_health_engine_rules_and_missing_telemetry():
    now = datetime.now(timezone.utc)
    # 1. Missing exporter -> UNKNOWN (never DOWN!)
    unk = evaluate_service_health(
        service_id=8, name="frontend", has_prometheus_exporter=False,
        prometheus_available=True, target_status="UNKNOWN", last_seen_at=None,
    )
    assert unk.status == "UNKNOWN" and unk.freshness == "MISSING"

    # 2. Prometheus unreachable -> UNKNOWN/UNAVAILABLE (scrape failure != app failure)
    unavail = evaluate_service_health(
        service_id=1, name="api-gateway", has_prometheus_exporter=True,
        prometheus_available=False, target_status="UP", last_seen_at=now,
    )
    assert unavail.status == "UNKNOWN" and unavail.freshness == "UNAVAILABLE"

    # 3. High error ratio -> DEGRADED
    deg = evaluate_service_health(
        service_id=4, name="booking-service", has_prometheus_exporter=True,
        prometheus_available=True, target_status="UP", last_seen_at=now,
        error_ratio_pct=12.5, p95_ms=50.0,
    )
    assert deg.status == "DEGRADED"

    # 4. Target DOWN -> DOWN
    down = evaluate_service_health(
        service_id=4, name="booking-service", has_prometheus_exporter=True,
        prometheus_available=True, target_status="DOWN", last_seen_at=now - timedelta(minutes=10),
    )
    assert down.status == "DOWN" and down.freshness == "STALE"


def test_live_services_health_summary_and_details_api():
    cfg = get_settings()
    app = create_app()
    client = TestClient(app)
    viewer_tok = create_access_token("m2-viewer", Role.VIEWER, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=15)
    hdr = {"Authorization": f"Bearer {viewer_tok}"}

    assert client.get("/api/v1/services/health/summary").status_code == 401
    r_sum = client.get("/api/v1/services/health/summary", headers=hdr)
    assert r_sum.status_code == 200
    body = r_sum.json()
    assert body["counts"]["total"] == 9
    assert body["counts"]["unknown"] == 2  # frontend & mysql-db have no exporters

    by_name = {x["name"]: x for x in body["items"]}
    assert by_name["frontend"]["health_status"] == "UNKNOWN"
    assert by_name["mysql-db"]["health_status"] == "UNKNOWN"
    assert by_name["notification-service"]["is_internal_only"] is True

    # Verify full 8-tab service detail + 404 on unknown service_id
    gw_id = by_name["api-gateway"]["service_id"]
    r_det = client.get(f"/api/v1/services/{gw_id}/details?window_minutes=30", headers=hdr)
    assert r_det.status_code == 200
    det = r_det.json()
    assert det["service"]["name"] == "api-gateway"
    assert det["scrape_availability_history"]["label"] == "SCRAPE_AVAILABILITY"
    assert "var-service=api-gateway" in det["grafana_url"]
    assert "from=now-30m&to=now" in det["grafana_url"]
    assert det["step_sec"] == 30
    assert "dependency_health" in det
    assert "health_history" in det
    assert client.get("/api/v1/services/99999/details", headers=hdr).status_code == 404

    # Verify new lightweight single-service health & history endpoints
    assert client.get(f"/api/v1/services/{gw_id}/health").status_code == 401
    r_hlth = client.get(f"/api/v1/services/{gw_id}/health", headers=hdr)
    assert r_hlth.status_code == 200
    assert r_hlth.json()["service_name"] == "api-gateway"
    assert "health" in r_hlth.json()
    assert client.get("/api/v1/services/99999/health", headers=hdr).status_code == 404

    assert client.get(f"/api/v1/services/{gw_id}/history").status_code == 401
    r_hist = client.get(f"/api/v1/services/{gw_id}/history?limit=10", headers=hdr)
    assert r_hist.status_code == 200
    assert r_hist.json()["label"] == "SCRAPE_AVAILABILITY"
    assert isinstance(r_hist.json()["transitions"], list)
    assert client.get("/api/v1/services/99999/history", headers=hdr).status_code == 404
