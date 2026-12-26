from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.core.security import Principal, Role
from backend.app.invariants import (
    ALLOWED_RO_VIEWS,
    BusinessEvidenceCollector,
    BusinessObservation,
    EvaluationStatus,
    InvariantEvaluationEngine,
    InvariantRegistry,
    ReadOnlyEvidenceDbAdapter,
    parse_movie_duration_minutes,
)
from backend.app.database.base import Base
from backend.app.models import AuditEvent, Incident, InvariantEvaluation, Service
from backend.app.rca.ranking_engine import RankingEngine
from backend.app.services import DiagnosticsService, InvariantService, RcaService


def _sqlite_ro_engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE v_inv01_booking_seat_lock (showtime_id INT, seat_no TEXT, booking_status TEXT, lock_count INT, is_consistent INT)"))
        conn.execute(text("CREATE TABLE v_inv01_orphan_seat_locks (showtime_id INT, seat_no TEXT, is_orphan_lock INT)"))
        conn.execute(text("CREATE TABLE v_inv02_booking_group_consistency (group_hash TEXT, row_count INT, distinct_customers INT, distinct_showtimes INT, distinct_statuses INT, ref_format_valid INT)"))
        conn.execute(text("CREATE TABLE v_inv03_paid_order_match (order_hash TEXT, has_payment_id INT, booking_row_count INT, booking_group_exists INT, amount_paise INT, booking_total_paise INT, updated_at TEXT)"))
        conn.execute(text("CREATE TABLE v_inv04_refund_state_check (order_hash TEXT, payment_status TEXT, has_refund_id INT, has_failure_reason INT, updated_at TEXT)"))
        conn.execute(text("CREATE TABLE v_inv05_cancelled_showtimes (booking_hash TEXT, status TEXT, show_date TEXT, show_time TEXT)"))
        conn.execute(text("CREATE TABLE v_inv07_inactive_owner_ids (owner_hash TEXT, is_active INT)"))
        conn.execute(text("CREATE TABLE v_inv08_showtime_intervals (theater_id INT, screen TEXT, show_date TEXT, show_time TEXT, duration_raw TEXT, start_dt TEXT)"))
        conn.execute(text("CREATE TABLE v_inv09_review_integrity (total_reviews INT, out_of_bound_ratings INT, duplicate_booking_reviews INT)"))
        conn.execute(text("CREATE TABLE v_inv10_settlement_totals (owner_hash TEXT, total_paid REAL, settlement_count INT, commission_pct REAL, gross_booking_sales REAL)"))
        conn.execute(text("CREATE TABLE v_inv11_screen_layout_integrity (theater_id INT, screen_name TEXT, row_count INT, total_seat_count INT, layout_json TEXT, defined_categories TEXT)"))
    return eng


def _aura_session():
    from sqlalchemy.orm import sessionmaker

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    db = Session()
    for name in ("api-gateway", "auth-service", "catalog-service", "booking-service", "payment-service", "admin-service"):
        db.add(Service(name=name, service_type="MICROSERVICE", port=8080, criticality_tier="HIGH", dependency_names=[], telemetry_sources={}, health_status="UP"))
    db.commit()
    return db


def test_ro_allowlist_and_duration_parser():
    assert len(ALLOWED_RO_VIEWS) == 11
    adapter = ReadOnlyEvidenceDbAdapter(enabled=True, engine=_sqlite_ro_engine())
    with pytest.raises(ValueError, match="ALLOWED_RO_VIEWS"):
        adapter.query_view("cinebook_auth.customer")

    assert parse_movie_duration_minutes("145 min") == 145
    assert parse_movie_duration_minutes("2h 25m") == 145
    assert parse_movie_duration_minutes("120") == 120
    assert parse_movie_duration_minutes(None) is None
    assert parse_movie_duration_minutes("unknown") is None


def test_disabled_or_unavailable_db_returns_insufficient_evidence():
    disabled = ReadOnlyEvidenceDbAdapter(enabled=False)
    data, ref, _ = disabled.collect_observation_data("INV-01")
    assert data == {}
    assert ref.startswith("blocked://")

    broken = ReadOnlyEvidenceDbAdapter(enabled=True, host="127.0.0.1", port=39999, password="bad", query_timeout_seconds=1.0)
    data2, ref2, _ = broken.collect_observation_data("INV-01")
    assert data2 == {}
    assert "unavailable" in ref2


def test_empty_dataset_yields_insufficient_evidence_never_fake_passed():
    eng = _sqlite_ro_engine()
    adapter = ReadOnlyEvidenceDbAdapter(enabled=True, engine=eng)
    collector = BusinessEvidenceCollector(db_evidence=adapter)
    reg = InvariantRegistry()
    engine = InvariantEvaluationEngine(registry=reg)
    for code in ("INV-01", "INV-02", "INV-03", "INV-04", "INV-05", "INV-07", "INV-08", "INV-09", "INV-10", "INV-11"):
        inv = reg.get(code)
        obs = collector.collect(inv)
        res = engine.evaluate(inv, obs)
        assert res.status == EvaluationStatus.INSUFFICIENT_EVIDENCE, f"{code} should be INSUFFICIENT_EVIDENCE when empty"


def test_valid_ro_views_pass_and_inv05_stays_honest_insufficient():
    eng = _sqlite_ro_engine()
    with eng.begin() as conn:
        conn.execute(text("INSERT INTO v_inv01_booking_seat_lock VALUES (10, 'A1', 'CONFIRMED', 1, 1)"))
        conn.execute(text("INSERT INTO v_inv02_booking_group_consistency VALUES ('grp-1', 2, 1, 1, 1, 1)"))
        conn.execute(text("INSERT INTO v_inv03_paid_order_match VALUES ('ord-1', 1, 1, 1, 50000, 50000, '2026-12-26')"))
        conn.execute(text("INSERT INTO v_inv04_refund_state_check VALUES ('ord-2', 'REFUNDED', 1, 1, '2026-12-26')"))
        conn.execute(text("INSERT INTO v_inv05_cancelled_showtimes VALUES ('bk-9', 'CANCELLED', '2026-12-27', '18:00:00')"))
        conn.execute(text("INSERT INTO v_inv08_showtime_intervals VALUES (1, 'Screen 1', '2026-12-27', '10:00:00', '120 min', '2026-12-27 10:00:00')"))
        conn.execute(text("INSERT INTO v_inv09_review_integrity VALUES (3, 0, 0)"))
        conn.execute(text("INSERT INTO v_inv10_settlement_totals VALUES ('own-1', 500.0, 1, 10.0, 1000.0)"))
        conn.execute(text("INSERT INTO v_inv11_screen_layout_integrity VALUES (1, 'Screen 1', 1, 10, :cfg, 'GOLD')"), {"cfg": '[{"row":"A","category":"GOLD","seatCount":10}]'})

    adapter = ReadOnlyEvidenceDbAdapter(enabled=True, engine=eng)
    collector = BusinessEvidenceCollector(db_evidence=adapter)
    reg = InvariantRegistry()
    engine = InvariantEvaluationEngine(registry=reg)

    for code in ("INV-01", "INV-02", "INV-03", "INV-04", "INV-08", "INV-09", "INV-10", "INV-11"):
        res = engine.evaluate(reg.get(code), collector.collect(reg.get(code)))
        assert res.status == EvaluationStatus.PASSED, f"{code} failed: {res.explanation}"

    res05 = engine.evaluate(reg.get("INV-05"), collector.collect(reg.get("INV-05")))
    assert res05.status == EvaluationStatus.INSUFFICIENT_EVIDENCE


def test_http200_normal_infra_missing_booking_triggers_incident_rca_diagnostics_audit():
    eng = _sqlite_ro_engine()
    with eng.begin() as conn:
        conn.execute(text("INSERT INTO v_inv01_orphan_seat_locks VALUES (10, 'A1', 1)"))

    db = _aura_session()
    try:
        adapter = ReadOnlyEvidenceDbAdapter(enabled=True, engine=eng)
        collector = BusinessEvidenceCollector(db_evidence=adapter)
        svc = InvariantService(db, collector=collector)
        actor = Principal(subject="tester", role=Role.OPERATOR)

        ev = svc.evaluate_one("INV-01", principal=actor)
        assert ev.status == "FAILED"
        assert ev.anomaly_kind == "BEHAVIORAL_ANOMALY"
        assert ev.incident_id is not None
        assert ev.anomaly_id is not None
        assert ev.evidence_id is not None

        inc = db.query(Incident).filter(Incident.incident_id == ev.incident_id).first()
        assert inc is not None

        # RCA ranker-v1.1 integration (graceful when telemetry backends unreachable)
        prom = PrometheusAdapter("http://127.0.0.1:19999", timeout_sec=0.5, max_retries=0)
        loki = LokiAdapter("http://127.0.0.1:19998", timeout_sec=0.5, max_retries=0)
        tempo = TempoAdapter("http://127.0.0.1:19997", timeout_sec=0.5, max_retries=0)
        rca = RcaService(db, prometheus=prom, loki=loki, tempo=tempo)
        analysis, candidates = rca.run_analysis(ev.incident_id, principal=actor)
        assert analysis is not None
        assert len(candidates) > 0

        # Active diagnostics preserves honest LIKELIHOOD_UNAVAILABLE
        diag = DiagnosticsService(db, prometheus=prom, loki=loki, tempo=tempo, evidence_collector=collector)
        sess, _ = diag.run_session(ev.incident_id, max_probes=2, principal=actor)
        assert sess is not None

        audits = db.query(AuditEvent).filter(AuditEvent.incident_id == ev.incident_id).all()
        assert len(audits) >= 1
    finally:
        db.close()


def test_temporal_stale_grace_duplicate_and_repeated_evaluation():
    reg = InvariantRegistry()
    engine = InvariantEvaluationEngine(registry=reg)
    inv = reg.get("INV-01")
    now = datetime.now(timezone.utc)

    stale = BusinessObservation("INV-01", "booking-service", "booking", "w1", now - timedelta(seconds=9999), {"booking_confirmed": True}, "RO_DB_VIEW")
    assert engine.evaluate(inv, stale, now_utc=now).status == EvaluationStatus.INSUFFICIENT_EVIDENCE

    pending = BusinessObservation("INV-01", "booking-service", "booking", "w2", now, {"booking_confirmed": True}, "RO_DB_VIEW", is_pending=True, event_age_sec=1.0)
    assert engine.evaluate(inv, pending, now_utc=now).status == EvaluationStatus.INSUFFICIENT_EVIDENCE

    dup1 = BusinessObservation("INV-01", "booking-service", "booking", "w3", now, {"booking_confirmed": True, "booking_record_exists": True, "seat_lock_consistent": True, "seat_locks": [[1, "A1"]]}, "RO_DB_VIEW", duplicate_key="k1")
    dup2 = BusinessObservation("INV-01", "booking-service", "booking", "w3", now, {"booking_confirmed": True, "booking_record_exists": True, "seat_lock_consistent": True, "seat_locks": [[1, "A1"]]}, "RO_DB_VIEW", duplicate_key="k1")
    assert engine.evaluate(inv, dup1, now_utc=now).status == EvaluationStatus.PASSED
    dup_res = engine.evaluate(inv, dup2, now_utc=now)
    assert dup_res.status in (EvaluationStatus.NOT_EVALUATED, EvaluationStatus.INSUFFICIENT_EVIDENCE)
