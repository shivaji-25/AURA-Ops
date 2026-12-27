from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import app


def _auth(role: Role = Role.VIEWER) -> dict[str, str]:
    s = get_settings()
    tok = create_access_token(
        f"swagger-{role.value.lower()}",
        role,
        secret=s.aura_jwt_secret,
        issuer=s.aura_jwt_issuer,
        audience=s.aura_jwt_audience,
        ttl_minutes=5,
    )
    return {"Authorization": f"Bearer {tok}"}


def test_openapi_and_swagger_typed_schemas() -> None:
    """API-01..API-04, API-18: Verify /openapi.json, /docs, and typed response models (no additionalProp1: {} on fixed endpoints)."""
    client = TestClient(app)
    r_spec = client.get("/openapi.json")
    assert r_spec.status_code == 200
    spec = r_spec.json()
    assert client.get("/docs").status_code == 200

    # Reported endpoint: GET /api/v1/overview/activity (limit default=8, min=1, max=25)
    act_op = spec["paths"]["/api/v1/overview/activity"]["get"]
    lim = next(p for p in act_op["parameters"] if p["name"] == "limit")
    assert lim["schema"]["default"] == 8
    assert lim["schema"]["minimum"] == 1
    assert lim["schema"]["maximum"] == 25
    act_schema = act_op["responses"]["200"]["content"]["application/json"]["schema"]
    assert "$ref" in act_schema and act_schema["$ref"].endswith("/OverviewActivityResponse")
    resolved = spec["components"]["schemas"]["OverviewActivityResponse"]
    assert {"checked_at", "active_incidents", "recent_incidents", "recent_anomalies", "pending_approvals", "totals"}.issubset(
        set(resolved["properties"].keys())
    )

    # All newly typed endpoints must reference explicit component schemas (not bare additionalProperties: true)
    expected_refs = [
        ("get", "/health/live", "LivenessResponse"),
        ("post", "/api/v1/auth/logout", "LogoutResponse"),
        ("get", "/api/v1/overview/summary", "OverviewSummaryResponse"),
        ("get", "/api/v1/overview/activity", "OverviewActivityResponse"),
        ("get", "/api/v1/audit/summary", "AuditSummaryResponse"),
        ("get", "/api/v1/services/health/summary", "ServicesHealthSummaryResponse"),
        ("get", "/api/v1/incidents/summary", "IncidentsSummaryResponse"),
        ("get", "/api/v1/anomalies/analytics", "AnomalyAnalyticsResponse"),
        ("get", "/api/v1/evidence/summary", "EvidenceSummaryResponse"),
        ("get", "/api/v1/rca/summary", "RcaSummaryResponse"),
        ("get", "/api/v1/invariants/scheduler/status", "InvariantSchedulerStatusResponse"),
        ("get", "/api/v1/telemetry/overview", "TelemetryOverviewResponse"),
        ("get", "/api/v1/remediation/history/{incident_id}", "RemediationHistoryResponse"),
        ("post", "/api/v1/remediation/recommend/{incident_id}", "RecommendResponse"),
        ("post", "/api/v1/remediation/simulate/{rec_id}", "SimulateResponse"),
    ]
    for method, path, model_name in expected_refs:
        js = spec["paths"][path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        assert js.get("$ref", "").endswith(f"/{model_name}"), f"{method.upper()} {path} expected {model_name}, got {js}"


def test_overview_activity_limit_validation_and_runtime_models() -> None:
    """API-05..API-19: Verify limit bounds (1/8/25 valid, 0/26/abc -> 422), auth (401), and runtime model serialization."""
    client = TestClient(app)
    hdr = _auth(Role.VIEWER)

    assert client.get("/api/v1/overview/activity").status_code == 401
    for good in (1, 8, 25):
        r = client.get(f"/api/v1/overview/activity?limit={good}", headers=hdr)
        assert r.status_code == 200, (good, r.text)
        body = r.json()
        assert len(body["recent_incidents"]) <= good
        assert len(body["recent_anomalies"]) <= good
        assert len(body["pending_approvals"]) <= min(good, 10)
        assert "open_incidents" in body["totals"] and "pending_approvals" in body["totals"]

    for bad in (0, 26, "abc"):
        r = client.get(f"/api/v1/overview/activity?limit={bad}", headers=hdr)
        assert r.status_code == 422, (bad, r.status_code, r.text)

    # Runtime validation smoke across all newly typed read-only endpoints (ADMIN has read oversight across these modules)
    admin_hdr = _auth(Role.ADMIN)
    assert client.get("/health/live").status_code == 200
    for ep in (
        "/api/v1/overview/summary?window_minutes=15",
        "/api/v1/audit/summary",
        "/api/v1/verification/executions?limit=5",
        "/api/v1/remediation/actions",
        "/api/v1/services/health/summary",
        "/api/v1/incidents/summary",
        "/api/v1/anomalies/analytics",
        "/api/v1/evidence/summary",
        "/api/v1/rca/summary",
        "/api/v1/invariants/scheduler/status",
        "/api/v1/telemetry/overview?service=api-gateway&window_minutes=15",
    ):
        resp = client.get(ep, headers=admin_hdr)
        assert resp.status_code == 200, f"{ep} failed: {resp.status_code} {resp.text}"
