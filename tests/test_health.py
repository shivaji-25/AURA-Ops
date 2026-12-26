from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import app

client = TestClient(app)


def test_health_live_endpoint():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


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
