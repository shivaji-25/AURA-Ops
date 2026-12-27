from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters import AdapterUnavailableError
from backend.app.adapters.tempo import ParsedTrace, SpanSummary
from backend.app.core.config import get_settings
from backend.app.core.security import Principal, Role, create_access_token
from backend.app.database.base import Base
from backend.app.main import app
from backend.app.models.evidence import EvidenceReference
from backend.app.models.incident import Incident
from backend.app.models.service import Service
from backend.app.normalization import normalize_trace_summary
from backend.app.schemas.evidence import EvidenceCreateRequest
from backend.app.services.evidence_service import EvidenceService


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


def _isolated_session():
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def test_ee_isolated_dedup_timestamps_zero_missing_redaction_and_csv() -> None:
    """UNIT/FIXTURE_BASED: EE-03..EE-17, EE-23, EE-46, EE-48, EE-54."""
    db = _isolated_session()
    svc = Service(name="booking-service", service_type="MICROSERVICE", port=8083, criticality_tier="CRITICAL", is_internal_only=False)
    db.add(svc)
    db.flush()
    inc = Incident(incident_key="INC-ISO-1", title="Slow booking", severity="CRITICAL", status="OPEN", source="AUTO_DETECTED", primary_service_id=svc.service_id)
    db.add(inc)
    db.commit()

    ev_svc = EvidenceService(db)
    op = Principal(subject="op-test", role=Role.OPERATOR)
    t1 = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)
    t2 = t1 + timedelta(minutes=1)

    # EE-03/04: Create with zero metric value + secret/PII in summary -> scrubbed & 0 preserved!
    e1, created1 = ev_svc.register_evidence(
        EvidenceCreateRequest(
            incident_id=inc.incident_id,
            service_name="booking-service",
            source_type="METRIC",
            external_system="PROMETHEUS",
            metric_name="http_error_ratio",
            metric_value=Decimal("0"),
            unit="ratio",
            summary="Bearer eyJhbGciOiJIUzI1NiJ9.aaa.bbb password=supersecret user@example.com =CMD|' /C calc'!A0",
            observed_at=t1,
        ),
        principal=op,
    )
    assert created1 is True
    assert e1.metric_value == Decimal("0")  # EE-15 zero preserved
    assert "supersecret" not in e1.summary_redacted  # EE-46 redacted
    assert "user@example.com" not in e1.summary_redacted
    assert "eyJhbGciOi" not in e1.summary_redacted

    # EE-08: Exact duplicate returns existing row (created=False)
    e_dup, created_dup = ev_svc.register_evidence(
        EvidenceCreateRequest(
            incident_id=inc.incident_id,
            service_name="booking-service",
            source_type="METRIC",
            external_system="PROMETHEUS",
            metric_name="http_error_ratio",
            metric_value=Decimal("0"),
            unit="ratio",
            summary="Bearer eyJhbGciOiJIUzI1NiJ9.aaa.bbb password=supersecret user@example.com =CMD|' /C calc'!A0",
            observed_at=t1,
        ),
        principal=op,
    )
    assert created_dup is False and e_dup.evidence_id == e1.evidence_id

    # EE-10: Equal metric value at DISTINCT timestamp creates a second row
    e2, created2 = ev_svc.register_evidence(
        EvidenceCreateRequest(
            incident_id=inc.incident_id,
            service_name="booking-service",
            source_type="METRIC",
            external_system="PROMETHEUS",
            metric_name="http_error_ratio",
            metric_value=Decimal("0"),
            unit="ratio",
            summary="Zero error ratio check",
            observed_at=t2,
        ),
        principal=op,
    )
    assert created2 is True and e2.evidence_id != e1.evidence_id

    # EE-14/16/17: Missing metric stays None; unavailable flag preserved
    e3, _ = ev_svc.register_evidence(
        EvidenceCreateRequest(
            incident_id=inc.incident_id,
            service_name="booking-service",
            source_type="METRIC",
            external_system="PROMETHEUS",
            metric_name="db_pool_utilization",
            metric_value=None,
            data_quality_status="UNAVAILABLE",
            is_available=False,
            summary="=SUM(1+1) pool unavailable",
            observed_at=t2,
        ),
        principal=op,
    )
    assert e3.metric_value is None and e3.is_available is False
    det = ev_svc.get_detail_bundle(e3.evidence_id)
    assert det["availability_state"] == "UNAVAILABLE"

    # EE-07: Invalid incident association -> 404
    try:
        ev_svc.register_evidence(
            EvidenceCreateRequest(incident_id=999999, source_type="METRIC", external_system="INTERNAL", summary="bad"),
            principal=op,
        )
        raise AssertionError("Expected 404 for nonexistent incident")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 404

    # EE-48: CSV formula-injection neutralization
    csv_out = ev_svc.export_csv(incident_id=inc.incident_id)
    assert "'=SUM(1+1)" in csv_out

    # EE-18..23: Filtering & global summary (no writes during reads — EE-54)
    before_cnt = db.scalar(select(func.count(EvidenceReference.evidence_id)))
    items, total = ev_svc.list_evidence(incident_id=inc.incident_id, q="pool", sort_by="observed_at", sort_dir="asc")
    assert total == 1 and items[0].evidence_id == e3.evidence_id
    summary = ev_svc.get_summary(incident_id=inc.incident_id)
    assert summary["total"] == 3 and summary["available_count"] == 2 and summary["unavailable_count"] == 1
    assert "missing_requirements_count" in summary
    assert db.scalar(select(func.count(EvidenceReference.evidence_id))) == before_cnt
    db.close()


def test_ee_incomplete_trace_and_unavailable_backends() -> None:
    """UNIT/FIXTURE_BASED: EE-27, EE-28, EE-41, EE-42."""
    db = _isolated_session()
    svc = EvidenceService(db)
    tid = "a" * 32

    class _IncompleteTempo:
        def get_trace(self, _tid: str) -> ParsedTrace:
            spans = [
                SpanSummary("s1", "missing-parent", "booking-service", "POST /book", None, True, start_ms=0.0, end_ms=None),
                SpanSummary("s2", "s1", "payment-service", "POST /pay", 50.0, False, start_ms=10.0, end_ms=60.0),
            ]
            sig = normalize_trace_summary(
                service_name="booking-service", trace_id=_tid, root_operation="POST /book",
                duration_ms=None, participating_services=["booking-service", "payment-service"],
                span_count=2, error_span_count=1, observed_at=1.0, external_ref=f"tempo://traces/{_tid}",
            )
            return ParsedTrace(_tid, "booking-service", "POST /book", None, ["booking-service", "payment-service"], spans, 1, 1000, sig)

    class _DownLoki:
        def query_logs(self, **_kw):
            raise AdapterUnavailableError("Loki down")

    class _DownTempo:
        def get_trace(self, _tid: str):
            raise AdapterUnavailableError("Tempo down")

    res = svc.correlate_by_trace(tid, loki=_DownLoki(), tempo=_IncompleteTempo())
    assert res["tempo_available"] is True
    assert res["loki_available"] is False
    assert res["trace"]["is_incomplete"] is True
    assert res["trace"]["spans"][0]["depth"] == 0
    assert res["trace"]["spans"][1]["depth"] == 1

    res2 = svc.correlate_by_trace(tid, loki=_DownLoki(), tempo=_DownTempo())
    assert res2["tempo_available"] is False and res2["loki_available"] is False
    db.close()


def test_module06_live_evidence_summary_timeline_details_trace_export_and_rbac() -> None:
    """LIVE_READ_ONLY: Verify live MySQL parity, RBAC, static route ordering, trace validation, recovery labeling, and CSV export."""
    client = TestClient(app)
    hdr = _auth_header(Role.VIEWER)

    assert client.get("/api/v1/evidence/summary").status_code == 401
    assert client.get("/api/v1/evidence/timeline").status_code == 401
    assert client.get("/api/v1/evidence/export").status_code == 401

    r_sum = client.get("/api/v1/evidence/summary", headers=hdr)
    assert r_sum.status_code == 200
    sd = r_sum.json()
    assert sd["total"] >= 1
    assert sd["available_count"] + sd["unavailable_count"] == sd["total"]
    assert sd["metric_count"] + sd["log_count"] + sd["trace_count"] + sd["additional_count"] == sd["total"]
    assert "by_source_type" in sd and "by_stance" in sd and "by_quality" in sd
    assert "missing_requirements_count" in sd

    r_add = client.get("/api/v1/evidence?source_type=ADDITIONAL&limit=5", headers=hdr)
    assert r_add.status_code == 200
    assert r_add.json()["total"] == sd["additional_count"]

    r_list = client.get("/api/v1/evidence?limit=10", headers=hdr)
    assert r_list.status_code == 200
    ld = r_list.json()
    assert ld["total"] == sd["total"]
    assert len(ld["items"]) >= 1
    first = ld["items"][0]
    assert "service_name" in first

    r_det = client.get(f"/api/v1/evidence/{first['evidence_id']}/details", headers=hdr)
    assert r_det.status_code == 200
    dd = r_det.json()
    assert dd["availability_state"] in ("AVAILABLE", "UNAVAILABLE")
    assert "dashboard_url" in dd["grafana_links"]
    assert client.get("/api/v1/evidence/9999999/details", headers=hdr).status_code == 404

    r_tl = client.get("/api/v1/evidence/timeline?limit=30", headers=hdr)
    assert r_tl.status_code == 200
    assert r_tl.json()["count"] >= 1

    r_rec = client.get("/api/v1/evidence/recovery-verification?limit=10", headers=hdr)
    assert r_rec.status_code == 200
    assert r_rec.json()["mode"] == "SIMULATION_ONLY"

    assert client.get("/api/v1/evidence/correlate/trace/not-a-hex-trace!", headers=hdr).status_code == 400
    r_tr_list = client.get("/api/v1/evidence?source_type=TRACE&limit=1", headers=hdr)
    if r_tr_list.status_code == 200 and r_tr_list.json()["items"]:
        tid = r_tr_list.json()["items"][0].get("trace_id")
        if tid:
            rt = client.get(f"/api/v1/evidence/correlate/trace/{tid}", headers=hdr)
            assert rt.status_code == 200
            assert rt.json()["evidence_count"] >= 1
            assert "%22" in rt.json()["grafana_links"]["tempo_trace_url"]

    rc = client.get("/api/v1/evidence/export?source_type=METRIC", headers=hdr)
    assert rc.status_code == 200
    assert "text/csv" in rc.headers.get("content-type", "")
    assert rc.text.splitlines()[0].startswith("evidence_id,observed_at")

    assert client.post(
        "/api/v1/evidence",
        json={"source_type": "METRIC", "external_system": "INTERNAL", "summary": "blocked"},
        headers=hdr,
    ).status_code == 403

    # operational_only=true filters out test-incident evidence while preserving DB records
    op_sum = client.get("/api/v1/evidence/summary?operational_only=true", headers=hdr).json()
    op_list = client.get("/api/v1/evidence?operational_only=true&limit=10", headers=hdr).json()
    assert op_sum["total"] <= sd["total"]
    assert op_list["total"] == op_sum["total"]
