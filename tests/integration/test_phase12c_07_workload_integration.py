from __future__ import annotations

import json
import subprocess

import pymysql
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.core.security import Principal, Role
from backend.app.database.base import Base
from backend.app.invariants import BusinessEvidenceCollector, ReadOnlyEvidenceDbAdapter
from backend.app.models import AuditEvent, Incident, Service
from backend.app.services import DiagnosticsService, InvariantService, RcaService
from experiments.business_workloads import (
    SyntheticWorkloadRunner,
    WorkloadConfig,
    assert_isolated_test_schema,
    assert_synthetic_email,
)


def _root_pw() -> str:
    inspect_out = subprocess.check_output(["docker", "inspect", "cinebook-mysql"], text=True)
    env_list = json.loads(inspect_out)[0]["Config"]["Env"]
    return next(item.split("=", 1)[1] for item in env_list if item.startswith("MYSQL_ROOT_PASSWORD="))


def test_isolation_guards_and_dry_run():
    for forbidden in ("cinebook_auth", "cinebook_booking", "cinebook_payment", "cinebook_admin", "cinebook_catalog", "aura_ops"):
        with pytest.raises(ValueError, match="Refusing write"):
            assert_isolated_test_schema(forbidden)
    with pytest.raises(ValueError, match="reserved '.invalid'"):
        assert_synthetic_email("realuser@gmail.com")

    out = SyntheticWorkloadRunner(WorkloadConfig(dry_run=True)).run()
    assert out["mode"] == "DRY_RUN"
    assert out["planned_counts"]["bookings"] == 20
    assert out["planned_counts"]["reviews"] == 10


def test_isolated_live_workload_coverage_and_dev_db_untouched():
    cfg = WorkloadConfig(seed=42, run_id="TEST-12C07")
    ro_env = cfg.load_ro_env()
    if not ro_env.get("AURA_TEST_RO_PASSWORD"):
        pytest.skip("backend/.env.test not configured")

    out = SyntheticWorkloadRunner(cfg).run(cleanup_after=False)
    val = out["validation"]
    assert val["total_registered"] == 11
    assert val["conclusive_count"] == 9
    assert val["passed_count"] == 9
    assert val["failed_count"] == 0
    assert val["insufficient_count"] == 2
    assert val["conclusive_coverage_pct"] == 81.82

    by_code = {r["invariant_code"]: r for r in val["results"]}
    assert by_code["INV-05"]["status"] == "INSUFFICIENT_EVIDENCE"
    assert by_code["INV-06"]["status"] == "PASSED"
    assert by_code["INV-07"]["status"] == "INSUFFICIENT_EVIDENCE"

    # Verify dev cinebook_* business tables remain untouched (0 bookings/movies/reviews)
    conn = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=_root_pw())
    try:
        with conn.cursor() as cur:
            for tbl in ("cinebook_booking.booking", "cinebook_catalog.movie", "cinebook_payment.payment_order", "cinebook_booking.review"):
                cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                assert cur.fetchone()[0] == 0, f"Dev table {tbl} should remain untouched!"
    finally:
        conn.close()


def test_negative_isolated_settlement_overpayment_triggers_aiops_pipeline():
    cfg = WorkloadConfig(seed=42, run_id="NEG-12C07")
    ro_env = cfg.load_ro_env()
    if not ro_env.get("AURA_TEST_RO_PASSWORD"):
        pytest.skip("backend/.env.test not configured")

    # Seed isolated test DB then inject overpayment in aura_test_cinebook_admin.settlement ONLY
    SyntheticWorkloadRunner(cfg).run(cleanup_after=False)
    conn = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=_root_pw())
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE aura_test_cinebook_admin.settlement SET amount = 9999.00 WHERE settlement_id = 9501")
        conn.commit()

        ro_adapter = ReadOnlyEvidenceDbAdapter(
            enabled=True,
            host=ro_env["AURA_TEST_RO_HOST"],
            port=int(ro_env["AURA_TEST_RO_PORT"]),
            username=ro_env["AURA_TEST_RO_USER"],
            password=ro_env["AURA_TEST_RO_PASSWORD"],
            database=ro_env["AURA_TEST_RO_DB"],
        )
        collector = BusinessEvidenceCollector(gateway_base_url=cfg.gateway_url, db_evidence=ro_adapter)

        # Isolated in-memory aura_ops session
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(eng)
        db = sessionmaker(bind=eng, autoflush=False, autocommit=False)()
        try:
            db.add(Service(name="admin-service", service_type="MICROSERVICE", port=8086, criticality_tier="MEDIUM", dependency_names=[], telemetry_sources={}, health_status="UP"))
            db.commit()
            actor = Principal(subject="neg-tester", role=Role.OPERATOR)
            svc = InvariantService(db, collector=collector)
            ev = svc.evaluate_one("INV-10", principal=actor)
            assert ev.status == "FAILED"
            assert ev.anomaly_kind == "BEHAVIORAL_ANOMALY"
            assert ev.incident_id is not None

            prom = PrometheusAdapter("http://127.0.0.1:19999", timeout_sec=0.5, max_retries=0)
            loki = LokiAdapter("http://127.0.0.1:19998", timeout_sec=0.5, max_retries=0)
            tempo = TempoAdapter("http://127.0.0.1:19997", timeout_sec=0.5, max_retries=0)
            analysis, cands = RcaService(db, prometheus=prom, loki=loki, tempo=tempo).run_analysis(ev.incident_id, principal=actor)
            assert analysis is not None and len(cands) > 0
            sess, _ = DiagnosticsService(db, prometheus=prom, loki=loki, tempo=tempo, evidence_collector=collector).run_session(ev.incident_id, max_probes=1, principal=actor)
            assert sess is not None
            assert db.query(Incident).filter(Incident.incident_id == ev.incident_id).first() is not None
            assert db.query(AuditEvent).filter(AuditEvent.incident_id == ev.incident_id).count() >= 1
        finally:
            db.close()
    finally:
        # Restore clean synthetic seed so isolated test DB stays consistent
        SyntheticWorkloadRunner(WorkloadConfig(seed=42, run_id="SYNTH-12C07")).run(cleanup_after=False)
        conn.close()
