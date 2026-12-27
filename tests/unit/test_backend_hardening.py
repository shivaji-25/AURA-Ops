from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import get_settings
from backend.app.core.security import Role, _is_token_revoked, create_access_token
from backend.app.database import Base, get_db
from backend.app.main import create_app
from backend.app.models.user import AuraOpsUser


def _isolated_client() -> tuple[TestClient, sessionmaker]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    app = create_app()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal


def test_starlette_404_and_405_use_standard_error_envelope() -> None:
    client, _ = _isolated_client()
    r404 = client.get("/api/v1/nonexistent-path-check")
    assert r404.status_code == 404
    body404 = r404.json()
    assert body404["error"]["code"] == "NOT_FOUND"
    assert body404["error"]["request_id"].startswith("req-")

    r405 = client.delete("/api/v1/services")
    assert r405.status_code == 405
    body405 = r405.json()
    assert body405["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert body405["error"]["request_id"].startswith("req-")


def test_is_token_revoked_fails_closed_on_db_outage_and_open_only_on_missing_table() -> None:
    class _MissingTableDb:
        def query(self, _model):
            raise RuntimeError("sqlite3.OperationalError: no such table: revoked_tokens")

    class _DownDb:
        def query(self, _model):
            raise RuntimeError("Lost connection to MySQL server during query")

    assert _is_token_revoked(_MissingTableDb(), "jti-1", app_env="testing") is False

    # In development and production, even a missing revoked_tokens table MUST fail closed (503).
    with pytest.raises(HTTPException) as exc_dev:
        _is_token_revoked(_MissingTableDb(), "jti-1", app_env="development")
    assert exc_dev.value.status_code == 503

    with pytest.raises(HTTPException) as exc_prod:
        _is_token_revoked(_MissingTableDb(), "jti-1", app_env="production")
    assert exc_prod.value.status_code == 503

    with pytest.raises(HTTPException) as exc:
        _is_token_revoked(_DownDb(), "jti-1", app_env="testing")
    assert exc.value.status_code == 503


def test_admin_cannot_demote_own_role() -> None:
    client, SessionLocal = _isolated_client()
    s = get_settings()
    with SessionLocal() as db:
        admin = AuraOpsUser(
            username="self-admin",
            email="self-admin@example.com",
            password_hash="not-used-in-jwt-test",
            role="ADMIN",
            is_active=True,
            created_by="test",
            created_at=datetime.now(timezone.utc),
        )
        db.add(admin)
        db.commit()
        admin_id = admin.user_id

    tok = create_access_token(
        "self-admin",
        Role.ADMIN,
        secret=s.aura_jwt_secret,
        issuer=s.aura_jwt_issuer,
        audience=s.aura_jwt_audience,
        ttl_minutes=5,
    )
    resp = client.patch(
        f"/api/v1/users/{admin_id}",
        json={"role": "VIEWER"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert resp.status_code == 400
    assert "cannot remove their own ADMIN role" in resp.json()["error"]["message"]


def test_rbac_role_matrix_separation_of_duties() -> None:
    """Verify strict RBAC matrix: Admin, Operator, Approver, and Viewer permissions."""
    client, _ = _isolated_client()
    s = get_settings()

    def _hdr(role: Role, sub: str) -> dict[str, str]:
        tok = create_access_token(
            sub,
            role,
            secret=s.aura_jwt_secret,
            issuer=s.aura_jwt_issuer,
            audience=s.aura_jwt_audience,
            ttl_minutes=5,
        )
        return {"Authorization": f"Bearer {tok}"}

    viewer = _hdr(Role.VIEWER, "rbac-viewer")
    operator = _hdr(Role.OPERATOR, "rbac-operator")
    approver = _hdr(Role.APPROVER, "rbac-approver")
    admin = _hdr(Role.ADMIN, "rbac-admin")

    # VIEWER: read-only access, 403 on all Operator, Approver, and Admin actions
    assert client.get("/api/v1/incidents", headers=viewer).status_code == 200
    assert client.get("/api/v1/anomalies", headers=viewer).status_code == 200
    assert client.post("/api/v1/detection/run", json={}, headers=viewer).status_code == 403
    assert client.post("/api/v1/rca/analyze/999999", json={}, headers=viewer).status_code == 403
    assert client.post("/api/v1/diagnostics/incidents/999999/run", json={}, headers=viewer).status_code == 403
    assert client.post("/api/v1/remediation/recommend/999999", json={}, headers=viewer).status_code == 403
    assert client.post("/api/v1/approvals/999999/approve", json={}, headers=viewer).status_code == 403
    assert client.get("/api/v1/users", headers=viewer).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=viewer).status_code == 403
    assert client.get("/api/v1/audit/verify-chain", headers=viewer).status_code == 403

    # OPERATOR: investigation + request recovery allowed (!= 403); approval & admin forbidden (403)
    assert client.post("/api/v1/rca/analyze/999999", json={}, headers=operator).status_code == 404
    assert client.post("/api/v1/diagnostics/incidents/999999/run", json={}, headers=operator).status_code == 404
    assert client.post("/api/v1/remediation/recommend/999999", json={}, headers=operator).status_code == 404
    assert client.post("/api/v1/approvals/999999/approve", json={}, headers=operator).status_code == 403
    assert client.get("/api/v1/users", headers=operator).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=operator).status_code == 403
    assert client.get("/api/v1/audit/verify-chain", headers=operator).status_code == 403

    # APPROVER: approve/reject allowed (!= 403); operator investigation, monitoring & admin forbidden (403)
    assert client.get("/api/v1/overview/summary", headers=approver).status_code == 403
    assert client.get("/api/v1/services", headers=approver).status_code == 403
    assert client.get("/api/v1/anomalies", headers=approver).status_code == 403
    assert client.post("/api/v1/approvals/999999/approve", json={}, headers=approver).status_code == 404
    assert client.post("/api/v1/approvals/999999/reject", json={}, headers=approver).status_code == 404
    assert client.post("/api/v1/detection/run", json={}, headers=approver).status_code == 403
    assert client.post("/api/v1/rca/analyze/999999", json={}, headers=approver).status_code == 403
    assert client.get("/api/v1/diagnostics/probes", headers=approver).status_code == 403
    assert client.post("/api/v1/diagnostics/incidents/999999/run", json={}, headers=approver).status_code == 403
    assert client.post("/api/v1/remediation/recommend/999999", json={}, headers=approver).status_code == 403
    assert client.get("/api/v1/users", headers=approver).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=approver).status_code == 403
    assert client.get("/api/v1/audit/verify-chain", headers=approver).status_code == 403
    assert client.get("/api/v1/audit", headers=approver).status_code == 403

    # VIEWER: forbidden from Active Diagnostics, Recommendations, Approvals, Verification, Audit
    assert client.get("/api/v1/diagnostics/probes", headers=viewer).status_code == 403
    assert client.get("/api/v1/remediation/recommendations", headers=viewer).status_code == 403
    assert client.get("/api/v1/approvals", headers=viewer).status_code == 403
    assert client.get("/api/v1/verification/executions", headers=viewer).status_code == 403
    assert client.get("/api/v1/audit", headers=viewer).status_code == 403

    # OPERATOR: forbidden from Audit History and User Management
    assert client.get("/api/v1/audit", headers=operator).status_code == 403

    # ADMIN: platform management & read oversight allowed; NO Operator/Approver/Diagnostics powers (403)
    assert client.get("/api/v1/users", headers=admin).status_code == 200
    assert client.get("/api/v1/audit", headers=admin).status_code == 200
    assert client.get("/api/v1/audit/verify-chain", headers=admin).status_code == 200
    assert client.get("/api/v1/diagnostics/probes", headers=admin).status_code == 403
    assert client.post("/api/v1/rca/analyze/999999", json={}, headers=admin).status_code == 403
    assert client.post("/api/v1/diagnostics/incidents/999999/run", json={}, headers=admin).status_code == 403
    assert client.post("/api/v1/remediation/recommend/999999", json={}, headers=admin).status_code == 403
    assert client.post("/api/v1/approvals/999999/approve", json={}, headers=admin).status_code == 403
    assert client.post("/api/v1/approvals/999999/reject", json={}, headers=admin).status_code == 403


def test_rbac_session_downgrade_deactivation_last_admin_and_row_scoping() -> None:
    """Verify live DB role/active checks on existing JWTs, SYSTEM_AGENT login block, last-admin guard, and row scoping."""
    from backend.app.core.passwords import hash_password
    from backend.app.models import Incident, RecoveryApproval, RemediationAction

    client, SessionLocal = _isolated_client()
    s = get_settings()
    with SessionLocal() as db:
        admin = AuraOpsUser(
            username="root-admin",
            email="root-admin@example.com",
            password_hash=hash_password("AdminPass!123"),
            role="ADMIN",
            is_active=True,
            created_by="test",
            created_at=datetime.now(timezone.utc),
        )
        op_user = AuraOpsUser(
            username="live-op",
            email="live-op@example.com",
            password_hash=hash_password("OpPass!123"),
            role="OPERATOR",
            is_active=True,
            created_by="test",
            created_at=datetime.now(timezone.utc),
        )
        eng_user = AuraOpsUser(
            username="engine-bot",
            email="engine-bot@example.com",
            password_hash=hash_password("EngPass!123"),
            role="SYSTEM_AGENT",
            is_active=True,
            created_by="test",
            created_at=datetime.now(timezone.utc),
        )
        inc_crit = Incident(incident_key="CRIT-1", title="Critical outage", severity="CRITICAL", status="OPEN", source="AUTO_DETECTED")
        inc_low = Incident(incident_key="LOW-1", title="Minor warning", severity="LOW", status="OPEN", source="AUTO_DETECTED")
        db.add_all([admin, op_user, eng_user, inc_crit, inc_low])
        db.flush()
        act = RemediationAction(
            recommendation_uid="REC-SCOPE-1",
            incident_id=inc_low.incident_id,
            action_code="INSPECT_CONNECTION_POOL",
            target_service_name="booking-service",
            execution_mode="SIMULATION_ONLY",
            status="PENDING_APPROVAL",
            risk_level="LOW",
            risk_score=0.2,
            risk_factors_json={},
            blast_radius_status="ISOLATED",
            blast_radius_json={},
            policy_decision="APPROVAL_REQUIRED",
            policy_version="v1",
            policy_reason="test",
            approval_required=True,
            explanation="test",
            supporting_evidence_json=[],
            required_additional_evidence_json=[],
            binding_hash="b" * 64,
            created_by="live-op",
        )
        db.add(act)
        db.flush()
        db.add(
            RecoveryApproval(
                approval_uid="APR-SCOPE-1",
                action_id=act.action_id,
                incident_id=inc_low.incident_id,
                status="PENDING",
                binding_hash="b" * 64,
                policy_version="v1",
                requested_by="live-op",
                expires_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
        admin_id, op_id = admin.user_id, op_user.user_id
        crit_id, low_id = inc_crit.incident_id, inc_low.incident_id

    admin_tok = create_access_token("root-admin", Role.ADMIN, secret=s.aura_jwt_secret, issuer=s.aura_jwt_issuer, audience=s.aura_jwt_audience, ttl_minutes=5)
    op_tok = create_access_token("live-op", Role.OPERATOR, secret=s.aura_jwt_secret, issuer=s.aura_jwt_issuer, audience=s.aura_jwt_audience, ttl_minutes=5)
    appr_tok = create_access_token("appr-1", Role.APPROVER, secret=s.aura_jwt_secret, issuer=s.aura_jwt_issuer, audience=s.aura_jwt_audience, ttl_minutes=5)

    # 1. SYSTEM_AGENT cannot be assigned via /users or used for login
    assert client.post("/api/v1/users", json={"username": "bad-eng", "email": "b@e.com", "password": "Password!123", "role": "SYSTEM_AGENT"}, headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 400
    assert client.post("/api/v1/auth/login", json={"identifier": "engine-bot", "password": "EngPass!123"}).status_code == 403

    # 2. Row scoping: ADMIN sees CRITICAL incidents only; APPROVER sees linked approval incidents only
    admin_incs = client.get("/api/v1/incidents", headers={"Authorization": f"Bearer {admin_tok}"}).json()
    assert [i["incident_id"] for i in admin_incs["items"]] == [crit_id]
    assert client.get(f"/api/v1/incidents/{low_id}", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 404

    appr_incs = client.get("/api/v1/incidents", headers={"Authorization": f"Bearer {appr_tok}"}).json()
    assert [i["incident_id"] for i in appr_incs["items"]] == [low_id]
    assert client.get(f"/api/v1/incidents/{crit_id}", headers={"Authorization": f"Bearer {appr_tok}"}).status_code == 404

    # 3. Downgraded user loses OPERATOR privileges immediately on existing JWT
    assert client.patch(f"/api/v1/users/{op_id}", json={"role": "VIEWER"}, headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.post(f"/api/v1/rca/analyze/{low_id}", json={}, headers={"Authorization": f"Bearer {op_tok}"}).status_code == 403

    # 4. Deactivated user gets 401 immediately on existing JWT
    assert client.patch(f"/api/v1/users/{op_id}", json={"is_active": False}, headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.get("/api/v1/incidents", headers={"Authorization": f"Bearer {op_tok}"}).status_code == 401

    # 5. Last active admin cannot be deactivated or demoted
    assert client.patch(f"/api/v1/users/{admin_id}", json={"is_active": False}, headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 400
