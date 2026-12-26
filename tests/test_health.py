from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import app

client = TestClient(app)


def test_health_live_endpoint():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_root_redirects_to_docs():
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"


def test_docs_endpoint_returns_200():
    response = client.get("/docs")
    assert response.status_code == 200


def test_favicon_returns_204():
    response = client.get("/favicon.ico")
    assert response.status_code == 204


def test_health_readiness_endpoint():
    response = client.get("/health")
    assert response.status_code in (200, 503)
    body = response.json()
    assert body["status"] in ("ok", "degraded")
    assert "version" in body
    assert "service" in body
    assert {"mysql", "prometheus", "loki", "tempo"} <= set(body["dependencies"].keys())


def test_unknown_route_returns_404():
    response = client.get("/this-route-definitely-does-not-exist")
    assert response.status_code == 404


def test_list_services_v1():
    cfg = get_settings()
    token = create_access_token(
        "health-smoke",
        Role.VIEWER,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
    )
    response = client.get("/api/v1/services", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    items = response.json()["items"]
    names = {s["name"] for s in items}
    assert "api-gateway" in names
    assert "booking-service" in names
