"""Security unit tests for Phase 12B auth, Argon2id, CSRF, revocation, RBAC, rate limit & containment."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.passwords import hash_password, verify_password
from backend.app.core.rate_limit import SlidingWindowRateLimiter, login_limiter
from backend.app.core.security import CSRF_HEADER_NAME, SESSION_COOKIE_NAME, Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.main import create_app
from backend.app.models.user import AuraOpsUser
from backend.app.services import AuditService
from experiments.runners.experiment_runner import run_all_scenarios

TEST_SECRET = "phase12b-auth-test-secret-minimum-32-chars-long"


def _setup_app():
    login_limiter.reset()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    db = SessionLocal()
    db.add(AuraOpsUser(username="admin1", email="admin1@local", password_hash=hash_password("AdminPass!123"), role="ADMIN", is_active=True))
    db.add(AuraOpsUser(username="viewer1", email="viewer1@local", password_hash=hash_password("ViewerPass!123"), role="VIEWER", is_active=True))
    db.add(AuraOpsUser(username="inactive1", email="inactive1@local", password_hash=hash_password("InactivePass!1"), role="VIEWER", is_active=False))
    db.commit()
    db.close()

    app = create_app()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True)
    return TestClient(app), SessionLocal


def test_argon2id_hashing_and_verification() -> None:
    h = hash_password("StrongPass!42")
    assert h.startswith("$argon2id$")
    assert verify_password("StrongPass!42", h) is True
    assert verify_password("WrongPass!42", h) is False
    with pytest.raises(ValueError, match="8 characters"):
        hash_password("short")


def test_login_cookie_csrf_me_logout_revocation_and_audit() -> None:
    client, SessionLocal = _setup_app()

    # Invalid password -> 401
    assert client.post("/api/v1/auth/login", json={"identifier": "admin1", "password": "wrong"}).status_code == 401
    # Inactive user -> 401
    assert client.post("/api/v1/auth/login", json={"identifier": "inactive1", "password": "InactivePass!1"}).status_code == 401

    # Valid login sets HttpOnly cookie and returns CSRF token
    r_login = client.post("/api/v1/auth/login", json={"identifier": "admin1@local", "password": "AdminPass!123"})
    assert r_login.status_code == 200
    body = r_login.json()
    assert body["username"] == "admin1"
    assert body["role"] == "ADMIN"
    assert "password_hash" not in body
    csrf = body["csrf_token"]
    assert csrf and len(csrf) >= 16
    assert SESSION_COOKIE_NAME in r_login.cookies

    # /me works via cookie
    assert client.get("/api/v1/auth/me").status_code == 200

    # Cookie mutation WITHOUT CSRF header -> 403
    r_nocsrf = client.post("/api/v1/users", json={"username": "op1", "email": "op1@local", "password": "OperatorPass!1", "role": "OPERATOR"})
    assert r_nocsrf.status_code == 403

    # Cookie mutation WITH valid CSRF header -> 201
    r_user = client.post(
        "/api/v1/users",
        json={"username": "op1", "email": "op1@local", "password": "OperatorPass!1", "role": "OPERATOR"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert r_user.status_code == 201
    assert r_user.json()["role"] == "OPERATOR"

    # Admin cannot deactivate self -> 400
    admin_id = body["user_id"]
    assert client.patch(f"/api/v1/users/{admin_id}", json={"is_active": False}, headers={CSRF_HEADER_NAME: csrf}).status_code == 400

    # Duplicate username -> 409
    assert client.post(
        "/api/v1/users",
        json={"username": "op1", "email": "other@local", "password": "OperatorPass!1", "role": "VIEWER"},
        headers={CSRF_HEADER_NAME: csrf},
    ).status_code == 409

    # Logout revokes jti -> reusing same token returns 401
    saved_tok = r_login.cookies.get(SESSION_COOKIE_NAME)
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {saved_tok}"}).status_code == 401

    # Audit chain intact
    db = SessionLocal()
    try:
        ok, _, broken = AuditService(db).verify_chain()
        assert ok is True and broken is None
    finally:
        db.close()


def test_user_management_rbac_and_expired_token() -> None:
    client, _ = _setup_app()
    viewer_tok = create_access_token("viewer1", Role.VIEWER, secret=TEST_SECRET)
    expired_tok = create_access_token("viewer1", Role.VIEWER, secret=TEST_SECRET, ttl_minutes=-1)

    assert client.get("/api/v1/users", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401


def test_rate_limiter_returns_429() -> None:
    lim = SlidingWindowRateLimiter(max_requests=2, window_sec=60)
    assert lim.check("k")[0] is True
    assert lim.check("k")[0] is True
    ok, retry = lim.check("k")
    assert ok is False and retry >= 1

    client, _ = _setup_app()
    codes = [client.post("/api/v1/auth/login", json={"identifier": "bad", "password": "bad"}).status_code for _ in range(11)]
    assert 429 in codes
    login_limiter.reset()


def test_phase11_containment_no_hardcoded_rca_rank() -> None:
    recs = run_all_scenarios(run_id="CONTAIN-TEST", include_live_f01=False)
    for r in recs:
        if r.scenario_id != "F12":
            assert r.rca_ground_truth_rank is None, f"{r.scenario_id} leaked hardcoded rank!"
            assert r.rca_top_candidate is None, f"{r.scenario_id} leaked hardcoded candidate!"
