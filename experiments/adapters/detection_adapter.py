from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.app.adapters import PrometheusAdapter
from backend.app.detection import (
    DetectionEngine,
    FeatureExtractor,
    IsolationForestDetector,
    RollingZScoreDetector,
    ServiceDetectionReport,
    StaticThresholdDetector,
)


@dataclass(frozen=True)
class DetectionAdapterOutput:
    service_name: str
    report: ServiceDetectionReport
    anomalies_for_rca: list[dict[str, Any]]
    detector_summary: dict[str, Any]
    latency_ms: float
    evidence_refs: list[str]


def run_detection_on_adapters(
    *,
    prometheus: PrometheusAdapter,
    service_name: str,
    now_utc: datetime,
    window_minutes: int = 10,
    step_sec: int = 15,
    max_staleness_sec: float = 3600.0,
    service_criticality: str = "HIGH",
    iforest_detector: IsolationForestDetector | None = None,
) -> DetectionAdapterOutput:
    """Execute unmodified Phase 5 DetectionEngine (Threshold + Stabilized Z-Score + Isolation Forest).

    Receives NO ground-truth labels; preserves every individual detector output,
    model readiness state, disagreements, and missing evidence honestly.
    """
    t0 = time.perf_counter()
    extractor = FeatureExtractor(prometheus)
    extracted = extractor.extract_service_features(
        service_name,
        window_minutes=window_minutes,
        step_sec=step_sec,
        now_utc=now_utc,
        max_staleness_sec=max_staleness_sec,
    )
    engine = DetectionEngine(
        threshold_detector=StaticThresholdDetector(),
        zscore_detector=RollingZScoreDetector(z_threshold=3.0, min_samples=5),
        iforest_detector=iforest_detector or IsolationForestDetector(),
    )
    report = engine.evaluate_service(
        service_name,
        extracted,
        service_criticality=service_criticality,
        window_label=f"{window_minutes}m",
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    anomalies_for_rca: list[dict[str, Any]] = []
    per_metric: dict[str, dict[str, Any]] = {}
    evidence_refs: list[str] = []
    missing_metrics: list[str] = []

    for r in report.results:
        det_name = r.detector_type.value
        dq_val = r.data_quality_status.value
        sev_val = r.severity.value
        if r.external_ref:
            evidence_refs.append(r.external_ref)
        model_status = str(
            r.metadata.get("model_status")
            or ("READY" if det_name == "ISOLATION_FOREST" and dq_val == "VALID" else "MODEL_NOT_READY")
        )
        entry = {
            "detector_name": det_name,
            "detector_version": r.detector_version,
            "is_anomaly": r.is_anomaly,
            "observed_value": r.observed_value,
            "baseline_value": r.expected_value,
            "expected_range": r.expected_range,
            "raw_score": r.raw_score,
            "threshold": r.threshold,
            "severity": sev_val,
            "data_quality_status": dq_val,
            "model_status": model_status if det_name == "ISOLATION_FOREST" else "STATISTICAL",
            "explanation": r.explanation,
            "detected_at": r.detected_at.isoformat() if r.detected_at else None,
        }
        per_metric.setdefault(r.metric_or_feature_key, {})[det_name] = entry
        if dq_val in ("MISSING", "UNAVAILABLE", "INSUFFICIENT_DATA") and det_name != "ISOLATION_FOREST":
            if r.metric_or_feature_key not in missing_metrics:
                missing_metrics.append(r.metric_or_feature_key)
        if r.is_anomaly:
            anomalies_for_rca.append(
                {
                    "anomaly_id": len(anomalies_for_rca) + 1,
                    "service_name": service_name,
                    "metric_or_event_key": r.metric_or_feature_key,
                    "detector_name": det_name,
                    "detector_version": r.detector_version,
                    "observed_value": r.observed_value,
                    "baseline_value": r.expected_value,
                    "anomaly_score": r.raw_score,
                    "severity": sev_val,
                    "data_quality_status": dq_val,
                    "detected_at": r.detected_at or now_utc,
                }
            )

    policy = report.policy
    flagged_by_metric = {
        m: [d for d, info in dets.items() if info["is_anomaly"]]
        for m, dets in per_metric.items()
    }
    disagreements = [
        f"{m}: flagged={sorted(fl)}, unflagged={sorted(d for d in per_metric[m] if d not in fl)}"
        for m, fl in flagged_by_metric.items()
        if 0 < len(fl) < len(per_metric[m])
    ]

    iforest_status = next(
        (
            str(r.metadata.get("model_status") or ("READY" if r.data_quality_status.value == "VALID" else "MODEL_NOT_READY"))
            for r in report.results
            if r.detector_type.value == "ISOLATION_FOREST"
        ),
        "MODEL_NOT_READY",
    )

    summary: dict[str, Any] = {
        "service_name": service_name,
        "any_anomaly": any(r.is_anomaly for r in report.results),
        "anomaly_count": len(anomalies_for_rca),
        "policy_flagged": bool(policy.flagged) if policy else False,
        "policy_agreeing_detectors": list(policy.agreeing_detectors) if policy else [],
        "policy_disagreeing_detectors": list(policy.disagreeing_detectors) if policy else [],
        "policy_reason": policy.reason if policy else None,
        "detector_disagreement": bool(disagreements),
        "disagreement_details": disagreements,
        "missing_evidence_metrics": missing_metrics,
        "iforest_model_status": iforest_status,
        "per_metric": per_metric,
    }
    return DetectionAdapterOutput(
        service_name=service_name,
        report=report,
        anomalies_for_rca=anomalies_for_rca,
        detector_summary=summary,
        latency_ms=latency_ms,
        evidence_refs=sorted(set(evidence_refs)),
    )
