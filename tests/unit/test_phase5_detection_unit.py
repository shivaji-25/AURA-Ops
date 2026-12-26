"""Isolated unit tests for AURA-Ops Phase 5 anomaly detection engine (synthetic fixtures ONLY)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.adapters import PrometheusAdapter
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Principal, Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.detection import (
    DetectionEngine,
    ExtractedFeatureSeries,
    IsolationForestDetector,
    QualityStatus,
    RollingZScoreDetector,
    SeverityLevel,
    StaticThresholdDetector,
    ThresholdRule,
    TimePoint,
    classify_severity,
    compute_rolling_baseline,
    evaluate_combined_policy,
    evaluate_predictions,
    validate_series,
)
from backend.app.main import create_app
from backend.app.services import AnomalyService, DetectionScheduler, ServiceRegistryService

TEST_SECRET = "phase5-unit-test-secret-minimum-32-chars-long"


def _series(svc: str, metric: str, values: list[float], *, status: QualityStatus = QualityStatus.VALID) -> ExtractedFeatureSeries:
    start = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)
    pts = [TimePoint(observed_at=start + timedelta(seconds=15 * i), value=v) for i, v in enumerate(values)]
    return ExtractedFeatureSeries(
        service_name=svc,
        feature_name=metric,
        unit="ratio",
        status=status,
        points=pts if status == QualityStatus.VALID else [],
        latest_value=pts[-1].value if (pts and status == QualityStatus.VALID) else None,
        latest_observed_at=pts[-1].observed_at if (pts and status == QualityStatus.VALID) else None,
        external_ref=f"fixture://{svc}/{metric}",
    )


def _make_sqlite_env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    return SessionLocal


def test_data_quality_missing_stale_duplicates_and_counter_resets() -> None:
    now = datetime(2026, 12, 24, 12, 10, 0, tzinfo=timezone.utc)
    raw = [
        (now - timedelta(seconds=60), 10.0),
        (now - timedelta(seconds=60), 12.0),  # duplicate ts
        (now - timedelta(seconds=45), float("nan")),  # invalid
        (now - timedelta(seconds=30), 20.0),
        (now - timedelta(seconds=15), 5.0),  # counter reset!
        (now, None),  # missing
    ]
    rep = validate_series(raw, min_samples=1, is_counter=True, now_utc=now, max_staleness_sec=180)
    assert rep.dropped_duplicates == 1
    assert rep.dropped_invalid == 2
    assert rep.counter_resets == 1
    assert len(rep.valid_points) == 2

    stale_rep = validate_series([(now - timedelta(minutes=10), 1.0)], now_utc=now, max_staleness_sec=60)
    assert stale_rep.status == QualityStatus.STALE


def test_threshold_detector_normal_persistence_and_breach() -> None:
    det = StaticThresholdDetector([ThresholdRule(metric_name="process_cpu_usage", upper_warning=0.75, upper_critical=0.90, consecutive_required=2)])

    r_norm = det.detect(_series("catalog-service", "process_cpu_usage", [0.2, 0.3, 0.4]))
    assert r_norm is not None and r_norm.is_anomaly is False

    # Single transient spike must NOT trigger when consecutive_required=2
    r_transient = det.detect(_series("catalog-service", "process_cpu_usage", [0.2, 0.3, 0.95]))
    assert r_transient is not None and r_transient.is_anomaly is False

    # 2 consecutive critical breaches MUST trigger
    r_crit = det.detect(_series("catalog-service", "process_cpu_usage", [0.2, 0.91, 0.95]), service_criticality="CRITICAL")
    assert r_crit is not None and r_crit.is_anomaly is True
    assert r_crit.severity == SeverityLevel.CRITICAL


def test_zscore_detector_normal_outlier_zero_std_and_warmup() -> None:
    det = RollingZScoreDetector(z_threshold=3.0, min_samples=5)

    # Insufficient baseline -> INSUFFICIENT_DATA
    r_warm = det.detect(_series("catalog-service", "http_latency_p95", [0.1, 0.11, 0.12]))
    assert r_warm.is_anomaly is False
    assert r_warm.data_quality_status == QualityStatus.INSUFFICIENT_DATA

    # Zero std dev (constant metric) -> never divides by zero
    r_const = det.detect(_series("catalog-service", "http_latency_p95", [0.5] * 10))
    assert r_const.is_anomaly is False
    assert r_const.raw_score == 0.0

    # Constant baseline with genuine jump (0.5 -> 1.2s): floored v1.1 flags cleanly (Z=14.0, no div-by-zero)
    r_shift = det.detect(_series("catalog-service", "http_latency_p95", [0.5] * 9 + [1.2]))
    assert r_shift.is_anomaly is True
    assert r_shift.raw_score == 14.0
    assert r_shift.metadata["raw_z_score"] is None

    # Unfloored baseline mode preserves old constant_shift behavior (is_anomaly=False, no inf)
    det_unfloored = RollingZScoreDetector(z_threshold=3.0, min_samples=5, use_variance_floor=False)
    r_shift_raw = det_unfloored.detect(_series("catalog-service", "http_latency_p95", [0.5] * 9 + [1.2]))
    assert r_shift_raw.is_anomaly is False
    assert r_shift_raw.metadata.get("constant_shift") is True

    # Clear positive outlier -> flagged
    r_out = det.detect(_series("catalog-service", "http_latency_p95", [0.18, 0.20, 0.22, 0.19, 0.21, 0.20, 0.19, 0.21, 0.80]))
    assert r_out.is_anomaly is True
    assert r_out.raw_score is not None and r_out.raw_score > 3.0

    # Near-zero variance idle-to-active transition (reproduces api-gateway Z=43236.24 problem!)
    tiny_hist = [0.066665 + (i % 2) * 1e-6 for i in range(12)] + [0.12]
    r_idle = det.detect(_series("api-gateway", "http_request_rate", tiny_hist))
    assert r_idle.is_anomaly is False
    assert r_idle.metadata["raw_z_score"] is not None and r_idle.metadata["raw_z_score"] > 1000
    assert r_idle.raw_score is not None and r_idle.raw_score < 3.0

    # Genuine sustained abnormal deviation (10x normal request rate) -> still flagged!
    r_real_spike = det.detect(_series("api-gateway", "http_request_rate", [0.10] * 12 + [1.50]))
    assert r_real_spike.is_anomaly is True
    assert r_real_spike.raw_score is not None and r_real_spike.raw_score > 3.0

    # Reproducible unfloored baseline mode preserved for research comparison
    det_raw = RollingZScoreDetector(z_threshold=3.0, min_samples=5, use_variance_floor=False)
    r_raw = det_raw.detect(_series("api-gateway", "http_request_rate", tiny_hist))
    assert r_raw.is_anomaly is True
    assert r_raw.raw_score is not None and r_raw.raw_score > 1000


def test_baseline_excludes_current_observation_and_missing_safe() -> None:
    b_low = compute_rolling_baseline(service_name="svc", metric_name="cpu", history_values=[0.1, 0.2], min_samples=5)
    assert b_low.status == QualityStatus.INSUFFICIENT_DATA
    assert b_low.mean is None

    b_ok = compute_rolling_baseline(service_name="svc", metric_name="cpu", history_values=[0.1, 0.12, 0.11, 0.09, 0.1, 0.11, 0.1, 0.12], min_samples=5)
    assert b_ok.status == QualityStatus.VALID
    assert b_ok.mean is not None and b_ok.median is not None and b_ok.p95 is not None


def test_isolation_forest_not_ready_train_and_inference() -> None:
    det = IsolationForestDetector(min_training_samples=20, n_estimators=50, contamination=0.05, random_state=42)
    # Not ready initially
    res_nr = det.detect(service_name="catalog-service", feature_vector=[0.1, 0.2], feature_order=["cpu", "lat"])
    assert res_nr.is_anomaly is False
    assert res_nr.metadata["model_status"] == "MODEL_NOT_READY"

    # Train on 60 deterministic continuous normal samples (avoids degenerate discrete 15-point grid)
    import numpy as np

    rng = np.random.default_rng(42)
    base_ts = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)
    ts_list = [base_ts + timedelta(seconds=15 * i) for i in range(60)]
    matrix = [[float(rng.normal(0.12, 0.015)), float(rng.normal(0.22, 0.025))] for _ in range(60)]
    state = det.train(service_name="catalog-service", feature_order=["cpu", "lat"], timestamps=ts_list, matrix=matrix)
    assert state.status == "READY"
    assert state.sample_count == 60

    # Normal point vs extreme multivariate outlier
    res_in = det.detect(service_name="catalog-service", feature_vector=[0.12, 0.22], feature_order=["cpu", "lat"])
    res_out = det.detect(service_name="catalog-service", feature_vector=[0.99, 9.50], feature_order=["cpu", "lat"])
    assert res_in.is_anomaly is False
    assert res_out.is_anomaly is True


def test_severity_policy_disagreement_and_evaluation_metrics() -> None:
    sev, reasons = classify_severity(metric_name="cpu", observed_value=0.95, critical_threshold=0.90, z_score=5.5, consecutive_violations=3, service_criticality="CRITICAL")
    assert sev == SeverityLevel.CRITICAL
    assert len(reasons) >= 3

    det_t = StaticThresholdDetector()
    det_z = RollingZScoreDetector(z_threshold=3.0, min_samples=5)
    # Constant-high series triggers Threshold (0.95>=0.90) but NOT Z-score (std=0) -> disagreement preserved!
    high_const = _series("catalog-service", "process_cpu_usage", [0.95] * 10)
    r_t = det_t.detect(high_const)
    r_z = det_z.detect(high_const)
    assert r_t is not None and r_t.is_anomaly is True
    assert r_z.is_anomaly is False
    pol = evaluate_combined_policy([r_t, r_z], min_agreeing_detectors=1)
    assert pol.flagged is True
    assert pol.agreeing_detectors == ["THRESHOLD"]
    assert pol.disagreeing_detectors == ["ZSCORE"]

    ev = evaluate_predictions(detector_name="test", y_true=[True, True, False, False], y_pred=[True, False, False, False])
    assert ev.precision == 1.0
    assert ev.recall == 0.5
    assert ev.false_positive_rate == 0.0


def test_anomaly_dedup_auto_incident_and_evidence_linking() -> None:
    SessionLocal = _make_sqlite_env()
    db = SessionLocal()
    try:
        reg = ServiceRegistryService(db, prometheus=None)
        reg.sync_registry(refresh_health=False)

        class _FakeExtractor:
            def extract_service_features(self, service_name: str, **_):
                if service_name == "catalog-service":
                    return {"process_cpu_usage": _series(service_name, "process_cpu_usage", [0.2] * 8 + [0.95, 0.96])}
                return {"exporter_availability": _series(service_name, "exporter_availability", [], status=QualityStatus.MISSING)}

        eng = DetectionEngine(min_agreeing_detectors=1)
        svc = AnomalyService(db, prometheus=PrometheusAdapter("http://unused:9090"), engine=eng, cooldown_sec=300)
        svc.extractor = _FakeExtractor()  # type: ignore[assignment]
        principal = Principal(subject="scheduler-test", role=Role.SYSTEM_AGENT)

        run1 = svc.run_detection(service_names=["catalog-service", "frontend"], window_minutes=30, principal=principal)
        assert run1["anomalies_flagged"] >= 1
        assert run1["anomalies_persisted"] >= 1
        assert run1["incidents_created"] == 1
        assert run1["unavailable_or_missing_checks"] >= 1

        # Second identical sweep within cooldown MUST deduplicate both anomaly and incident!
        run2 = svc.run_detection(service_names=["catalog-service", "frontend"], window_minutes=30, principal=principal)
        assert run2["anomalies_persisted"] == 0
        assert run2["incidents_created"] == 0
    finally:
        db.close()


def test_scheduler_lifecycle_and_api_rbac() -> None:
    count = {"n": 0}

    def _cycle():
        count["n"] += 1
        return {"ok": True}

    async def _run_sched():
        sched = DetectionScheduler(interval_sec=60, cycle_fn=_cycle)
        await sched.start()
        await asyncio.sleep(0.15)
        await sched.stop()
        return sched.status()

    st = asyncio.run(_run_sched())
    assert st["running"] is False
    assert st["cycles_completed"] >= 1

    # API RBAC & validation
    SessionLocal = _make_sqlite_env()
    app = create_app()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True)
    client = TestClient(app)

    tok_viewer = {"Authorization": f"Bearer {create_access_token('v', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_op = {"Authorization": f"Bearer {create_access_token('o', Role.OPERATOR, secret=TEST_SECRET)}"}

    assert client.get("/api/v1/anomalies").status_code == 401
    assert client.post("/api/v1/detection/run", json={}, headers=tok_viewer).status_code == 403
    assert client.post("/api/v1/detection/train", json={}, headers=tok_op).status_code == 403
    assert client.post("/api/v1/detection/run", json={"window_minutes": 1}, headers=tok_op).status_code == 422
    assert client.get("/api/v1/detection/status", headers=tok_viewer).status_code == 200


def test_build_feature_matrix_empty_feature_order() -> None:
    from backend.app.detection.feature_extractor import FeatureExtractor

    ts, matrix = FeatureExtractor.build_feature_matrix({}, [])
    assert ts == []
    assert matrix == []

