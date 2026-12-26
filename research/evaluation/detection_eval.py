from __future__ import annotations

import math
import time
import tracemalloc
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np

from backend.app.detection import (
    ExtractedFeatureSeries,
    IsolationForestDetector,
    QualityStatus,
    RollingZScoreDetector,
    StaticThresholdDetector,
    TimePoint,
)
from research.evaluation.metrics import compute_binary_metrics


def _make_series(service: str, metric: str, values: list[float], base_ts: datetime) -> ExtractedFeatureSeries:
    pts = [
        TimePoint(observed_at=base_ts + timedelta(seconds=15 * i), value=float(v), quality=QualityStatus.VALID)
        for i, v in enumerate(values)
    ]
    return ExtractedFeatureSeries(
        service_name=service,
        feature_name=metric,
        unit="unit",
        status=QualityStatus.VALID,
        points=pts,
        latest_value=pts[-1].value,
        latest_observed_at=pts[-1].observed_at,
        external_ref=f"eval://ml/{service}/{metric}",
    )


def _naive_original_zscore(history: list[float], latest: float, z_thresh: float = 3.0) -> tuple[bool, float | None]:
    """Original unstabilized Z-score (NO variance floor / NO min_abs_delta!) for Task 6 comparison."""
    if len(history) < 5:
        return False, None
    arr = np.asarray(history, dtype=float)
    mu = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1))
    if sd <= 0.0:
        return False, 0.0
    z = (latest - mu) / sd
    return abs(z) >= z_thresh, round(z, 4)


def run_detection_ml_evaluation(*, seed: int = 2026) -> dict[str, Any]:
    """Evaluate all 5 detectors on strictly separated normal-only train & held-out labeled test sets."""
    rng = np.random.default_rng(seed)
    base_ts = datetime(2026, 12, 26, 4, 0, 0, tzinfo=timezone.utc)

    # Normal-only training matrix (N=120 observations) for Isolation Forest (NO test overlap!)
    train_cpu = np.clip(rng.normal(0.18, 0.03, size=120), 0.05, 0.35)
    train_lat = np.clip(rng.normal(0.14, 0.025, size=120), 0.05, 0.30)
    train_err = np.clip(rng.normal(0.005, 0.003, size=120), 0.0, 0.02)
    train_mat = [[float(c), float(l), float(e)] for c, l, e in zip(train_cpu, train_lat, train_err)]
    feat_order = ["process_cpu_usage", "http_latency_p95", "http_error_ratio"]

    if_det = IsolationForestDetector(contamination=0.05, min_training_samples=20, random_state=seed)
    t_tr0 = time.perf_counter()
    tracemalloc.start()
    train_ts = [base_ts + timedelta(seconds=15 * i) for i in range(len(train_mat))]
    if_det.train(service_name="eval-svc", feature_order=feat_order, timestamps=train_ts, matrix=train_mat)
    _, tr_peak_b = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if_train_ms = round((time.perf_counter() - t_tr0) * 1000.0, 2)

    # Held-out labeled test cases (N=60: 30 normal incl. 10 near-zero-variance idle-to-active transitions + 30 faults)
    cases: list[dict[str, Any]] = []
    # 20 steady normal
    for i in range(20):
        c_hist = list(np.clip(rng.normal(0.18, 0.025, 10), 0.05, 0.30))
        l_hist = list(np.clip(rng.normal(0.14, 0.02, 10), 0.05, 0.25))
        e_hist = list(np.clip(rng.normal(0.005, 0.002, 10), 0.0, 0.015))
        cases.append({"id": f"NORM-{i}", "y_true": False, "metric": "process_cpu_usage", "hist": c_hist, "val": float(np.clip(rng.normal(0.18, 0.025), 0.05, 0.30)), "vec": [float(c_hist[-1]), float(l_hist[-1]), float(e_hist[-1])]})
    # 10 tricky normal idle-to-active transitions (tiny variance -> breaks naive Z-score!)
    for i in range(10):
        hist = [0.005 + float(rng.normal(0.0, 0.0004)) for _ in range(10)]
        val = 0.08 + float(rng.uniform(0.01, 0.05))
        cases.append({"id": f"IDLE-{i}", "y_true": False, "metric": "http_request_rate", "hist": hist, "val": val, "vec": [0.18, 0.14, 0.005]})
    # 30 fault cases (CPU, latency, error ratio, mild & severe)
    for i in range(10):
        hist = list(np.clip(rng.normal(0.18, 0.02, 10), 0.05, 0.30))
        val = float(rng.uniform(0.76, 0.98))
        cases.append({"id": f"CPU-{i}", "y_true": True, "metric": "process_cpu_usage", "hist": hist, "val": val, "vec": [val, 0.18, 0.006]})
    for i in range(10):
        hist = list(np.clip(rng.normal(0.14, 0.02, 10), 0.05, 0.25))
        val = float(rng.uniform(0.95, 2.50))
        cases.append({"id": f"LAT-{i}", "y_true": True, "metric": "http_latency_p95", "hist": hist, "val": val, "vec": [0.22, val, 0.008]})
    for i in range(10):
        hist = list(np.clip(rng.normal(0.005, 0.002, 10), 0.0, 0.015))
        val = float(rng.uniform(0.09, 0.45))
        cases.append({"id": f"ERR-{i}", "y_true": True, "metric": "http_error_ratio", "hist": hist, "val": val, "vec": [0.20, 0.20, val]})

    y_true = [c["y_true"] for c in cases]
    th = StaticThresholdDetector()
    zs_stab = RollingZScoreDetector(z_threshold=3.0, min_samples=5)

    det_preds: dict[str, list[bool]] = {
        "STATIC_THRESHOLD": [],
        "ROLLING_BASELINE_2SIGMA": [],
        "ORIGINAL_ZSCORE_NAIVE": [],
        "STABILIZED_ZSCORE_V1_1": [],
        "ISOLATION_FOREST": [],
    }
    det_lat_ms: dict[str, float] = {}

    # 1. Static Threshold
    t0 = time.perf_counter()
    for c in cases:
        s = _make_series("eval-svc", c["metric"], c["hist"] + [c["val"]], base_ts)
        r = th.detect(s)
        det_preds["STATIC_THRESHOLD"].append(bool(r and r.is_anomaly))
    det_lat_ms["STATIC_THRESHOLD"] = round((time.perf_counter() - t0) * 1000.0 / len(cases), 4)

    # 2. Rolling Statistical Baseline (mean + 2*std, no floor)
    t0 = time.perf_counter()
    for c in cases:
        flagged, _ = _naive_original_zscore(c["hist"], c["val"], z_thresh=2.0)
        det_preds["ROLLING_BASELINE_2SIGMA"].append(flagged)
    det_lat_ms["ROLLING_BASELINE_2SIGMA"] = round((time.perf_counter() - t0) * 1000.0 / len(cases), 4)

    # 3. Original Naive Z-score (3 sigma, no floor)
    t0 = time.perf_counter()
    for c in cases:
        flagged, _ = _naive_original_zscore(c["hist"], c["val"], z_thresh=3.0)
        det_preds["ORIGINAL_ZSCORE_NAIVE"].append(flagged)
    det_lat_ms["ORIGINAL_ZSCORE_NAIVE"] = round((time.perf_counter() - t0) * 1000.0 / len(cases), 4)

    # 4. Stabilized Z-score v1.1
    t0 = time.perf_counter()
    for c in cases:
        s = _make_series("eval-svc", c["metric"], c["hist"] + [c["val"]], base_ts)
        r = zs_stab.detect(s)
        det_preds["STABILIZED_ZSCORE_V1_1"].append(bool(r.is_anomaly))
    det_lat_ms["STABILIZED_ZSCORE_V1_1"] = round((time.perf_counter() - t0) * 1000.0 / len(cases), 4)

    # 5. Isolation Forest (trained strictly on normal-only train split!)
    t0 = time.perf_counter()
    for c in cases:
        r = if_det.detect(service_name="eval-svc", feature_vector=c["vec"], feature_order=feat_order)
        det_preds["ISOLATION_FOREST"].append(bool(r.is_anomaly))
    det_lat_ms["ISOLATION_FOREST"] = round((time.perf_counter() - t0) * 1000.0 / len(cases), 4)

    # Simulated 15s step window -> 240 windows/hr for false-alerts-per-hour projection
    summary: list[dict[str, Any]] = []
    for name, preds in det_preds.items():
        m = compute_binary_metrics(y_true, preds)
        fnr = round(m.fn / (m.fn + m.tp), 4) if (m.fn + m.tp) > 0 else None
        neg_n = m.fp + m.tn
        fa_per_hr = round((m.fp / neg_n) * 240.0, 2) if neg_n > 0 else None
        summary.append(
            {
                "detector": name,
                "n": len(y_true),
                "tp": m.tp,
                "fp": m.fp,
                "fn": m.fn,
                "tn": m.tn,
                "accuracy": m.accuracy,
                "precision": m.precision,
                "recall": m.recall,
                "f1": m.f1,
                "fpr": m.fpr,
                "fnr": fnr,
                "false_alerts_per_hr_proj": fa_per_hr,
                "mean_inference_ms": det_lat_ms[name],
                "train_time_ms": if_train_ms if name == "ISOLATION_FOREST" else 0.0,
                "train_peak_mem_kb": round(tr_peak_b / 1024.0, 1) if name == "ISOLATION_FOREST" else 0.0,
                "coverage": 1.0,
            }
        )

    return {
        "provenance": "SYNTHETIC_HELD_OUT_EVALUATION_NOT_LIVE_FAULT_CORPUS",
        "train_normal_samples": len(train_mat),
        "test_total_samples": len(cases),
        "test_positive_samples": sum(y_true),
        "test_negative_samples": len(y_true) - sum(y_true),
        "idle_to_active_stress_cases": 10,
        "summary": summary,
    }
