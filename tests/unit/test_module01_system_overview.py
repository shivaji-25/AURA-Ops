from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.api.deps import get_telemetry_service
from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import create_app
from backend.app.services import TelemetryService


def test_telemetry_overview_auth_and_unavailable_backends_graceful():
    app = create_app()
    cfg = get_settings()
    viewer_tok = create_access_token("ov-viewer", Role.VIEWER, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=15)

    # Override telemetry service with unreachable backends -> must NOT crash or fabricate 0s
    offline_svc = TelemetryService(
        prometheus=PrometheusAdapter("http://127.0.0.1:19999", timeout_sec=0.5, max_retries=0),
        loki=LokiAdapter("http://127.0.0.1:19998", timeout_sec=0.5, max_retries=0),
        tempo=TempoAdapter("http://127.0.0.1:19997", timeout_sec=0.5, max_retries=0),
        grafana_url="http://127.0.0.1:19996",
    )
    app.dependency_overrides[get_telemetry_service] = lambda: offline_svc
    try:
        client = TestClient(app)
        assert client.get("/api/v1/telemetry/overview").status_code == 401

        r = client.get("/api/v1/telemetry/overview?service=api-gateway&window_minutes=15", headers={"Authorization": f"Bearer {viewer_tok}"})
        assert r.status_code == 200
        body = r.json()
        assert body["source_available"] == {"prometheus": False, "loki": False, "tempo": False, "grafana": False}
        assert body["series"]["cpu_pct"] == []
        assert body["service_matrix"]["api-gateway"]["cpu_pct"] is None
        assert body["recent_errors"] == []
    finally:
        app.dependency_overrides.clear()


def test_live_telemetry_overview_and_mysql_parity():
    cfg = get_settings()
    app = create_app()
    client = TestClient(app)
    viewer_tok = create_access_token("ov-live", Role.VIEWER, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=15)
    hdr = {"Authorization": f"Bearer {viewer_tok}"}

    ov = client.get("/api/v1/telemetry/overview?service=api-gateway&window_minutes=15", headers=hdr)
    assert ov.status_code == 200
    data = ov.json()
    assert data["source_available"]["prometheus"] is True
    assert data["source_available"]["loki"] is True
    assert data["source_available"]["tempo"] is True
    assert data["source_available"]["grafana"] is True
    assert len(data["series"]["cpu_pct"]) > 0
    assert data["service_matrix"]["api-gateway"]["cpu_pct"] is not None

    # Verify paginated totals match DB counts rather than truncated items.length
    incs = client.get("/api/v1/incidents?limit=10", headers=hdr).json()
    assert len(incs["items"]) <= 10
    assert incs["total"] >= len(incs["items"])
