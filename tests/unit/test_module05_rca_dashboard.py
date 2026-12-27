from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database.connection import get_session_factory
from backend.app.main import app
from backend.app.rca.candidate_generator import CandidateHypothesis
from backend.app.rca.evidence_evaluator import EvidenceEvaluator
from backend.app.rca.incident_analyzer import IncidentContext
from backend.app.rca.trace_analyzer import analyze_parsed_trace, merge_intervals
from backend.app.adapters.tempo import ParsedTrace, SpanSummary
from backend.app.normalization import normalize_trace_summary


def _auth_header(role: Role = Role.VIEWER) -> dict[str, str]:
    s = get_settings()
    tok = create_access_token(
        f"mod05-{role.value.lower()}",
        role,
        secret=s.aura_jwt_secret,
        issuer=s.aura_jwt_issuer,
        audience=s.aura_jwt_audience,
        ttl_minutes=5,
    )
    return {"Authorization": f"Bearer {tok}"}


def test_evidence_evaluator_db_pool_precedence_fix() -> None:
    """Regression test: 'db_pool' anomaly must ONLY match DB_POOL_EXHAUSTION, never CPU/MEMORY."""
    now = datetime.now(timezone.utc)
    ctx = IncidentContext(
        incident_id=999,
        incident_key="INC-TEST",
        title="Pool test",
        source="AUTO_DETECTED",
        status="OPEN",
        severity="CRITICAL",
        primary_service_name="booking-service",
        primary_service_id=4,
        affected_services=["booking-service"],
        started_at=now,
        anomalies=[
            {
                "anomaly_id": 1,
                "service_name": "booking-service",
                "metric_or_event_key": "db_pool_utilization",
                "detector_name": "THRESHOLD",
                "detector_version": "v1",
                "observed_value": 0.99,
                "baseline_value": 0.2,
                "anomaly_score": 0.99,
                "severity": "CRITICAL",
                "data_quality_status": "VALID",
                "detected_at": now,
            }
        ],
    )
    cands = [
        CandidateHypothesis("CPU_SATURATION:booking-service", "CPU_SATURATION", "booking-service", "cpu", 0, True, ("METRIC",), ("CPU_SATURATION",), ()),
        CandidateHypothesis("DB_POOL_EXHAUSTION:booking-service", "DB_POOL_EXHAUSTION", "booking-service", "pool", 0, True, ("METRIC",), ("DB_POOL_SATURATION",), ()),
    ]
    bundles = EvidenceEvaluator().evaluate(
        context=ctx,
        candidates=cands,
        metrics=[],
        logs=[],
        traces=[],
        loki_unavailable_services=[],
        tempo_available=True,
    )
    by_cat = {b.candidate.cause_category: b for b in bundles}
    assert len(by_cat["DB_POOL_EXHAUSTION"].supporting) == 1
    assert len(by_cat["CPU_SATURATION"].supporting) == 0


def test_trace_analyzer_merges_parallel_child_spans() -> None:
    """Parallel downstream spans [0..100] and [0..100] must merge to 100ms, NOT sum to 200ms."""
    spans = [
        SpanSummary("root", None, "api-gateway", "GET /book", 120.0, False, start_ms=0.0, end_ms=120.0),
        SpanSummary("c1", "root", "catalog-service", "GET /show", 100.0, False, start_ms=10.0, end_ms=110.0),
        SpanSummary("c2", "root", "payment-service", "GET /status", 100.0, False, start_ms=10.0, end_ms=110.0),
    ]
    sig = normalize_trace_summary(
        service_name="api-gateway",
        trace_id="0" * 32,
        root_operation="GET /book",
        duration_ms=120.0,
        participating_services=["api-gateway", "catalog-service", "payment-service"],
        span_count=3,
        error_span_count=0,
        observed_at=1.0,
        external_ref="tempo://traces/" + ("0" * 32),
    )
    parsed = ParsedTrace("0" * 32, "api-gateway", "GET /book", 120.0, ["api-gateway", "catalog-service", "payment-service"], spans, 0, 1000, sig)
    item = analyze_parsed_trace(parsed)
    assert item is not None
    assert merge_intervals([(10.0, 110.0), (10.0, 110.0)]) == 100.0
    assert item.local_self_ms_by_service["api-gateway"] == 20.0


def test_module05_live_rca_apis_rbac_compare_and_export() -> None:
    """Verify live MySQL parity, RBAC, context bundle, comparison, and formula-safe export."""
    client = TestClient(app)
    hdr = _auth_header(Role.VIEWER)

    assert client.get("/api/v1/rca/summary").status_code == 401
    assert client.get("/api/v1/rca/incidents").status_code == 401

    r_sum = client.get("/api/v1/rca/summary", headers=hdr)
    assert r_sum.status_code == 200
    sdata = r_sum.json()
    assert sdata["total_analyses"] >= 1
    assert sdata["incidents_analyzed"] >= 1
    assert "by_status" in sdata and "by_ranking_version" in sdata

    r_list = client.get("/api/v1/rca/incidents?limit=10", headers=hdr)
    assert r_list.status_code == 200
    ldata = r_list.json()
    assert ldata["total"] >= 1 and len(ldata["items"]) >= 1

    # Pick an analyzed incident with >=1 run
    analyzed = next((i for i in ldata["items"] if i["latest_analysis_id"]), None)
    assert analyzed is not None
    inc_id = analyzed["incident_id"]

    r_ctx = client.get(f"/api/v1/rca/incidents/{inc_id}/context", headers=hdr)
    assert r_ctx.status_code == 200
    ctx = r_ctx.json()
    assert ctx["incident"]["incident_id"] == inc_id
    assert "first_abnormal_observed_at" in ctx
    assert "first_abnormal_source" in ctx
    assert isinstance(ctx.get("missing_evidence_count"), int)
    assert ctx["dependency_graph"]["node_count"] == 9
    assert ctx["dependency_graph"]["edge_count"] == 18
    assert "cinebook-app-obs" in ctx["grafana_url"]
    if ctx["candidates"]:
        c0 = ctx["candidates"][0]
        assert "service_name" in c0 and "is_dependency_only" in c0 and "belief_provenance" in c0

    # Nonexistent incident -> 404
    assert client.get("/api/v1/rca/incidents/9999999/context", headers=hdr).status_code == 404

    # VIEWER cannot trigger POST /analyze/{id}
    assert client.post(f"/api/v1/rca/analyze/{inc_id}", json={}, headers=hdr).status_code == 403

    # Export JSON and CSV
    aid = analyzed["latest_analysis_id"]
    rj = client.get(f"/api/v1/rca/analyses/{aid}/export?format=json", headers=hdr)
    assert rj.status_code == 200 and rj.json()["mode"] == "SIMULATION_ONLY"
    rc = client.get(f"/api/v1/rca/analyses/{aid}/export?format=csv", headers=hdr)
    assert rc.status_code == 200 and "text/csv" in rc.headers.get("content-type", "")
    assert "belief_provenance" in rc.text.splitlines()[0]

    # Compare two analyses when >=2 exist in history
    if len(ctx["history"]) >= 2:
        b_id = ctx["history"][-1]["analysis_id"]
        t_id = ctx["history"][0]["analysis_id"]
        rcmp = client.get(f"/api/v1/rca/compare?base_id={b_id}&target_id={t_id}", headers=hdr)
        assert rcmp.status_code == 200 and "diffs" in rcmp.json()

    # operational_only=true excludes MANUAL_TEST/SIMULATED/FIXTURE while preserving DB records
    op_sel = client.get("/api/v1/rca/incidents?operational_only=true&limit=25", headers=hdr).json()
    assert all(i["source"] not in ("MANUAL_TEST", "SIMULATED", "FIXTURE") for i in op_sel["items"])
    op_sum = client.get("/api/v1/rca/summary?operational_only=true", headers=hdr).json()
    assert op_sum["total_analyses"] <= sdata["total_analyses"]
