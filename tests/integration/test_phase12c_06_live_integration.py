from __future__ import annotations

from urllib.parse import urlparse

import pymysql
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.invariants import ALLOWED_RO_VIEWS, ReadOnlyEvidenceDbAdapter
from backend.app.main import create_app


def _ro_adapter_from_env() -> ReadOnlyEvidenceDbAdapter:
    cfg = get_settings()
    return ReadOnlyEvidenceDbAdapter(
        enabled=cfg.aura_ro_evidence_enabled,
        host=cfg.aura_ro_db_host,
        port=cfg.aura_ro_db_port,
        username=cfg.aura_ro_db_username,
        password=cfg.aura_ro_db_password,
        database=cfg.aura_ro_db_name,
        query_timeout_seconds=cfg.aura_ro_query_timeout_seconds,
    )


def test_live_ro_user_privilege_isolation_and_view_access():
    cfg = get_settings()
    if not cfg.aura_ro_evidence_enabled or not cfg.aura_ro_db_password:
        pytest.skip("AURA_RO_EVIDENCE_ENABLED is false or password not configured")

    adapter = _ro_adapter_from_env()
    for view in sorted(ALLOWED_RO_VIEWS):
        res = adapter.query_view(view, limit=5)
        assert res.available, f"RO view {view} failed: {res.error}"

    # Verify aura_ops_ro cannot access raw cinebook_* tables, aura_ops tables, or write
    ro_conn = pymysql.connect(
        host=cfg.aura_ro_db_host,
        port=cfg.aura_ro_db_port,
        user=cfg.aura_ro_db_username,
        password=cfg.aura_ro_db_password,
        database=cfg.aura_ro_db_name,
    )
    try:
        with ro_conn.cursor() as cur:
            for stmt in (
                "SELECT 1 FROM cinebook_auth.customer LIMIT 1",
                "SELECT 1 FROM cinebook_booking.booking LIMIT 1",
                "SELECT 1 FROM cinebook_payment.payment_order LIMIT 1",
                "SELECT 1 FROM aura_ops.users LIMIT 1",
                "DELETE FROM aura_ops_ro_views.v_inv01_booking_seat_lock LIMIT 1",
            ):
                with pytest.raises(pymysql.MySQLError):
                    cur.execute(stmt)
    finally:
        ro_conn.close()

    # Verify aura_ops_app remains isolated from cinebook_*
    u = urlparse(cfg.database_url.replace("mysql+pymysql://", "mysql://"))
    app_conn = pymysql.connect(host=u.hostname, port=u.port or 3306, user=u.username, password=u.password, database=u.path.lstrip("/"))
    try:
        with app_conn.cursor() as cur:
            with pytest.raises(pymysql.MySQLError):
                cur.execute("SELECT 1 FROM cinebook_auth.customer LIMIT 1")
    finally:
        app_conn.close()


def test_live_invariants_api_rbac_and_evaluate_all():
    cfg = get_settings()
    app = create_app()
    client = TestClient(app)

    viewer_tok = create_access_token("test-viewer", Role.VIEWER, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=15)
    op_tok = create_access_token("test-op", Role.OPERATOR, secret=cfg.aura_jwt_secret, issuer=cfg.aura_jwt_issuer, audience=cfg.aura_jwt_audience, ttl_minutes=15)

    assert client.get("/api/v1/invariants").status_code == 401
    assert client.post("/api/v1/invariants/evaluate-all", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403

    r_sum = client.get("/api/v1/invariants/summary", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert r_sum.status_code == 200
    assert r_sum.json()["total_registered"] == 11

    r_eval = client.post("/api/v1/invariants/evaluate-all", headers={"Authorization": f"Bearer {op_tok}"})
    assert r_eval.status_code == 200
    items = r_eval.json()
    assert len(items) == 11
    by_code = {x["invariant_code"]: x for x in items}
    assert by_code["INV-06"]["status"] == "PASSED"
    assert by_code["INV-05"]["status"] == "INSUFFICIENT_EVIDENCE"
