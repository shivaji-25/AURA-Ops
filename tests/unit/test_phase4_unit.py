"""Isolated unit tests for AURA-Ops Phase 4 backend (SQLite in-memory + MockTransport)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters import (
    AdapterQueryError,
    LokiAdapter,
    PrometheusAdapter,
    TempoAdapter,
)
from backend.app.core.config import Settings
from backend.app.core.redaction import redact_text
from backend.app.core.security import Role, create_access_token, decode_access_token
from backend.app.database import Base, get_db
from backend.app.main import create_app
from backend.app.normalization import (
    deduplicate_signals,
    normalize_metric_sample,
    parse_numeric_value,
)
from backend.app.services import AuditService

TEST_SECRET = "unit-test-only-secret-value-at-least-32-chars-long"


def _make_test_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    app = create_app()

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def _override_settings() -> Settings:
        return Settings(
            database_url="sqlite://",
            aura_jwt_secret=TEST_SECRET,
            auth_required=True,
            prometheus_url="http://mock-prom:9090",
            loki_url="http://mock-loki:3100",
            tempo_url="http://mock-tempo:3200",
        )

    from backend.app.core.config import get_settings

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    client = TestClient(app)
    return client, TestingSession


def _tok(role: Role, subject: str = "tester") -> dict[str, str]:
    token = create_access_token(subject, role, secret=TEST_SECRET)
    return {"Authorization": f"Bearer {token}"}


def test_config_rejects_short_jwt_secret_when_auth_required() -> None:
    cfg = Settings(aura_jwt_secret="too-short", auth_required=True)
    with pytest.raises(ValueError):
        cfg.validate_security()


def test_jwt_create_verify_and_reject_tampering() -> None:
    token = create_access_token("alice", Role.OPERATOR, secret=TEST_SECRET, ttl_minutes=5)
    claims = decode_access_token(token, secret=TEST_SECRET)
    assert claims["sub"] == "alice"
    assert claims["role"] == "OPERATOR"

    with pytest.raises(ValueError):
        decode_access_token(token, secret="wrong-secret-value-at-least-32-chars-long")
    with pytest.raises(ValueError):
        decode_access_token(token, secret=TEST_SECRET, issuer="other-issuer")
    with pytest.raises(ValueError):
        decode_access_token(token, secret=TEST_SECRET, audience="other-audience")


def test_redaction_scrubs_secrets_and_pii() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def "
        'password="MySecretPassword1" devOtp=123456 user=alice@example.com '
        "X-Internal-Api-Key=supersecretkey key=rzp_test_ABC123"
    )
    cleaned = redact_text(raw)
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "MySecretPassword1" not in cleaned
    assert "123456" not in cleaned
    assert "alice@example.com" not in cleaned
    assert "supersecretkey" not in cleaned
    assert "rzp_test_ABC123" not in cleaned


def test_normalization_never_turns_missing_into_zero() -> None:
    for bad, expected_quality in [(None, "MISSING"), ("", "MISSING"), ("NaN", "MISSING"), ("Inf", "MISSING"), ("abc", "INVALID")]:
        val, quality = parse_numeric_value(bad)
        assert val is None
        assert quality == expected_quality

    val_ok, q_ok = parse_numeric_value("42.5")
    assert val_ok == Decimal("42.5")
    assert q_ok == "VALID"

    s1 = normalize_metric_sample(
        service_name="catalog-service",
        metric_name="http_requests_total",
        unit="count",
        raw_value=None,
        observed_at=1700000000,
        external_ref="prometheus://test",
    )
    assert s1.metric_value is None
    assert s1.is_available is False
    assert s1.data_quality_status == "MISSING"
    assert s1.observed_at.tzinfo == timezone.utc

    assert len(deduplicate_signals([s1, s1])) == 1


def test_prometheus_adapter_mock_and_allowlist() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/query":
            return httpx.Response(200, json={"status": "success", "data": {"result": [{"value": [1700000000, "17"]}]}})
        if request.url.path == "/api/v1/targets":
            return httpx.Response(
                200,
                json={"data": {"activeTargets": [{"labels": {"service": "catalog-service"}, "health": "up"}]}},
            )
        return httpx.Response(404)

    adapter = PrometheusAdapter("http://mock-prom:9090", max_retries=0, transport=httpx.MockTransport(handler))
    sig = adapter.query_instant("catalog-service", "http_requests_total")
    assert sig.metric_value == Decimal("17.0")
    assert sig.data_quality_status == "VALID"
    assert adapter.get_targets_health()["catalog-service"] == "UP"

    with pytest.raises(AdapterQueryError):
        adapter.query_instant("evil-service", "http_requests_total")
    with pytest.raises(AdapterQueryError):
        adapter.query_instant("catalog-service", "up or vector(1)")


def test_loki_adapter_mock_and_redaction() -> None:
    now_ns = str(int(time.time() * 1e9))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"service": "auth-service", "level": "WARN"},
                            "values": [
                                [now_ns, "WARN [trace_id=0123456789abcdef0123456789abcdef span_id=0123456789abcdef] user=bob@example.com password=secret"]
                            ],
                        }
                    ]
                },
            },
        )

    adapter = LokiAdapter("http://mock-loki:3100", max_retries=0, transport=httpx.MockTransport(handler))
    end = datetime.now(timezone.utc)
    logs = adapter.query_logs(service="auth-service", severity="WARN", start_utc=end - timedelta(minutes=5), end_utc=end)
    assert len(logs) == 1
    assert logs[0].trace_id == "0123456789abcdef0123456789abcdef"
    assert "bob@example.com" not in logs[0].summary_redacted
    assert "secret" not in logs[0].summary_redacted

    with pytest.raises(AdapterQueryError):
        adapter.query_logs(trace_id='bad"injection', start_utc=end - timedelta(minutes=5), end_utc=end)


def test_tempo_adapter_mock_and_ready_fallback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ready":
            return httpx.Response(503, text="Ingester waiting")
        if request.url.path == "/api/search":
            return httpx.Response(200, json={"traces": [{"traceID": "abcdef0123456789abcdef0123456789"}]})
        if request.url.path == "/api/traces/abcdef0123456789abcdef0123456789":
            return httpx.Response(
                200,
                json={
                    "batches": [
                        {
                            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "api-gateway"}}]},
                            "scopeSpans": [
                                {
                                    "spans": [
                                        {
                                            "spanId": "1111111111111111",
                                            "name": "GET /api/admin/dashboard",
                                            "startTimeUnixNano": "1000000000",
                                            "endTimeUnixNano": "1050000000",
                                            "status": {"code": 1},
                                        }
                                    ]
                                }
                            ],
                        },
                        {
                            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "admin-service"}}]},
                            "scopeSpans": [
                                {
                                    "spans": [
                                        {
                                            "spanId": "2222222222222222",
                                            "parentSpanId": "1111111111111111",
                                            "name": "GET /api/admin/dashboard",
                                            "startTimeUnixNano": "1010000000",
                                            "endTimeUnixNano": "1040000000",
                                            "status": {"code": 2},
                                        }
                                    ]
                                }
                            ],
                        },
                    ]
                },
            )
        return httpx.Response(404)

    adapter = TempoAdapter("http://mock-tempo:3200", max_retries=0, transport=httpx.MockTransport(handler))
    assert adapter.health_check() is True
    parsed = adapter.get_trace("abcdef0123456789abcdef0123456789")
    assert parsed.root_service == "api-gateway"
    assert parsed.participating_services == ["admin-service", "api-gateway"]
    assert parsed.duration_ms == 50.0
    assert parsed.error_span_count == 1


def test_api_rbac_registry_incidents_evidence_and_audit_chain() -> None:
    client, SessionLocal = _make_test_env()

    # Unauthenticated protected endpoint -> 401
    assert client.get("/api/v1/services").status_code == 401

    # Viewer cannot mutate; Admin can sync registry idempotently
    assert client.post("/api/v1/services/sync?refresh_health=false", headers=_tok(Role.VIEWER)).status_code == 403
    r_sync1 = client.post("/api/v1/services/sync?refresh_health=false", headers=_tok(Role.ADMIN))
    assert r_sync1.status_code == 200
    assert r_sync1.json()["created"] == 9
    r_sync2 = client.post("/api/v1/services/sync?refresh_health=false", headers=_tok(Role.ADMIN))
    assert r_sync2.status_code == 200
    assert r_sync2.json()["created"] == 0
    assert r_sync2.json()["total"] == 9

    # Missing exporters stay UNKNOWN
    svcs = client.get("/api/v1/services", headers=_tok(Role.VIEWER)).json()["items"]
    by_name = {s["name"]: s for s in svcs}
    assert by_name["frontend"]["health_status"] == "UNKNOWN"
    assert by_name["mysql-db"]["health_status"] == "UNKNOWN"

    # Operator creates manual test incident; Viewer is forbidden
    inc_payload = {
        "title": "Manual unit test incident",
        "severity": "MEDIUM",
        "primary_service_id": by_name["catalog-service"]["service_id"],
        "source": "MANUAL_TEST",
    }
    assert client.post("/api/v1/incidents", json=inc_payload, headers=_tok(Role.VIEWER)).status_code == 403
    r_inc = client.post("/api/v1/incidents", json=inc_payload, headers=_tok(Role.OPERATOR))
    assert r_inc.status_code == 201
    inc_id = r_inc.json()["incident_id"]
    assert r_inc.json()["source"] == "MANUAL_TEST"

    # Invalid lifecycle transition OPEN -> RESOLVED must fail with 409
    r_bad = client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        json={"target_status": "RESOLVED", "rationale": "skip test"},
        headers=_tok(Role.OPERATOR),
    )
    assert r_bad.status_code == 409

    # Valid transitions OPEN -> INVESTIGATING -> RESOLVED
    assert client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        json={"target_status": "INVESTIGATING", "rationale": "checking logs"},
        headers=_tok(Role.OPERATOR),
    ).status_code == 200
    assert client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        json={"target_status": "RESOLVED", "rationale": "done"},
        headers=_tok(Role.OPERATOR),
    ).status_code == 200

    # Evidence deduplication (first 201, duplicate 200 with same ID)
    ev_payload = {
        "service_name": "catalog-service",
        "source_type": "METRIC",
        "external_system": "PROMETHEUS",
        "external_ref": "prometheus://test",
        "summary": "catalog-service password=should_redact",
        "metric_name": "http_requests_total",
        "metric_value": "12",
        "observed_at": "2026-12-24T12:00:00Z",
    }
    r_ev1 = client.post(f"/api/v1/incidents/{inc_id}/evidence", json=ev_payload, headers=_tok(Role.OPERATOR))
    r_ev2 = client.post(f"/api/v1/incidents/{inc_id}/evidence", json=ev_payload, headers=_tok(Role.OPERATOR))
    assert r_ev1.status_code == 201
    assert r_ev2.status_code == 200
    assert r_ev1.json()["evidence_id"] == r_ev2.json()["evidence_id"]
    assert "should_redact" not in r_ev1.json()["summary_redacted"]

    # Audit hash chain verifies intact
    r_chain = client.get("/api/v1/audit/verify-chain", headers=_tok(Role.ADMIN))
    assert r_chain.status_code == 200
    assert r_chain.json()["intact"] is True
    assert r_chain.json()["checked_count"] >= 4

    # Tamper simulation breaks chain verification
    db = SessionLocal()
    try:
        from backend.app.models import AuditEvent

        first = db.query(AuditEvent).order_by(AuditEvent.audit_id.asc()).first()
        first.event_hash = "0" * 64
        db.commit()
        intact, _, broken_id = AuditService(db).verify_chain()
        assert intact is False
        assert broken_id == first.audit_id
    finally:
        db.close()
