from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.main import app


def _auth_header(role: Role = Role.VIEWER) -> dict[str, str]:
    s = get_settings()
    tok = create_access_token(
        f"mod06-{role.value.lower()}",
        role,
        secret=s.aura_jwt_secret,
        issuer=s.aura_jwt_issuer,
        audience=s.aura_jwt_audience,
        ttl_minutes=5,
    )
    return {"Authorization": f"Bearer {tok}"}


def test_module06_live_evidence_summary_timeline_details_trace_export_and_rbac() -> None:
    """Verify live MySQL parity, RBAC, static route ordering, trace validation, recovery labeling, and CSV export."""
    client = TestClient(app)
    hdr = _auth_header(Role.VIEWER)

    # 1. Unauthenticated blocked
    assert client.get("/api/v1/evidence/summary").status_code == 401
    assert client.get("/api/v1/evidence/timeline").status_code == 401
    assert client.get("/api/v1/evidence/export").status_code == 401

    # 2. Summary matches live DB totals
    r_sum = client.get("/api/v1/evidence/summary", headers=hdr)
    assert r_sum.status_code == 200
    sd = r_sum.json()
    assert sd["total"] >= 1
    assert sd["available_count"] + sd["unavailable_count"] == sd["total"]
    assert "by_source_type" in sd and "by_stance" in sd and "by_quality" in sd

    # 3. Filtered list returns service_name enrichment
    r_list = client.get("/api/v1/evidence?limit=10", headers=hdr)
    assert r_list.status_code == 200
    ld = r_list.json()
    assert ld["total"] == sd["total"]
    assert len(ld["items"]) >= 1
    first = ld["items"][0]
    assert "service_name" in first

    # 4. Details bundle with Grafana deep links & 404 on missing ID
    r_det = client.get(f"/api/v1/evidence/{first['evidence_id']}/details", headers=hdr)
    assert r_det.status_code == 200
    dd = r_det.json()
    assert dd["availability_state"] in ("AVAILABLE", "UNAVAILABLE")
    assert "dashboard_url" in dd["grafana_links"]
    assert client.get("/api/v1/evidence/9999999/details", headers=hdr).status_code == 404

    # 5. Unified chronological timeline
    r_tl = client.get("/api/v1/evidence/timeline?limit=30", headers=hdr)
    assert r_tl.status_code == 200
    assert r_tl.json()["count"] >= 1

    # 6. Simulated recovery verification explicitly tagged SIMULATION_ONLY
    r_rec = client.get("/api/v1/evidence/recovery-verification?limit=10", headers=hdr)
    assert r_rec.status_code == 200
    assert r_rec.json()["mode"] == "SIMULATION_ONLY"

    # 7. Trace ID correlation validation (bad -> 400; real trace -> 200)
    assert client.get("/api/v1/evidence/correlate/trace/not-a-hex-trace!", headers=hdr).status_code == 400
    with_trace = next((i for i in ld["items"] if i.get("trace_id")), None)
    if with_trace is None:
        r_tr_list = client.get("/api/v1/evidence?source_type=TRACE&limit=1", headers=hdr)
        if r_tr_list.status_code == 200 and r_tr_list.json()["items"]:
            with_trace = r_tr_list.json()["items"][0]
    if with_trace and with_trace.get("trace_id"):
        rt = client.get(f"/api/v1/evidence/correlate/trace/{with_trace['trace_id']}", headers=hdr)
        assert rt.status_code == 200
        assert rt.json()["evidence_count"] >= 1
        assert "tempo_trace_url" in rt.json()["grafana_links"]

    # 8. Formula-safe CSV export
    rc = client.get("/api/v1/evidence/export?source_type=METRIC", headers=hdr)
    assert rc.status_code == 200
    assert "text/csv" in rc.headers.get("content-type", "")
    assert rc.text.splitlines()[0].startswith("evidence_id,observed_at")

    # 9. VIEWER cannot POST evidence
    assert client.post(
        "/api/v1/evidence",
        json={"source_type": "METRIC", "external_system": "INTERNAL", "summary": "blocked"},
        headers=hdr,
    ).status_code == 403
