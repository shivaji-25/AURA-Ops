from __future__ import annotations

from typing import Any

from .base import BaseDetector, DetectionResult, DetectorType, QualityStatus, SeverityLevel
from .baseline import compute_rolling_baseline
from .feature_extractor import ExtractedFeatureSeries
from .severity import classify_severity

# One-sided upper metrics: drops to 0 aren't usually latency/error anomalies
UPPER_ONLY_METRICS = frozenset(
    {"process_cpu_usage", "http_error_rate", "http_error_ratio", "http_latency_p95", "db_pool_utilization", "hikaricp_connections_active"}
)

# Configurable engineering floors preventing near-zero variance Z-score explosions
# (e.g., idle-to-active transitions). NOT claimed as experimentally validated thresholds.
DEFAULT_MIN_STD: dict[str, float] = {
    "http_request_rate": 0.05,
    "http_error_rate": 0.01,
    "http_error_ratio": 0.01,
    "http_latency_p95": 0.05,
    "process_cpu_usage": 0.02,
    "jvm_heap_used_bytes": 5_000_000.0,
    "jvm_threads_live": 2.0,
    "hikaricp_connections_active": 1.0,
    "db_pool_utilization": 0.05,
}

DEFAULT_MIN_ABS_DELTA: dict[str, float] = {
    "http_request_rate": 0.25,
    "http_error_rate": 0.02,
    "http_error_ratio": 0.02,
    "http_latency_p95": 0.15,
    "process_cpu_usage": 0.05,
    "jvm_heap_used_bytes": 15_000_000.0,
    "jvm_threads_live": 5.0,
    "hikaricp_connections_active": 2.0,
    "db_pool_utilization": 0.10,
}


class RollingZScoreDetector(BaseDetector):
    """Rolling statistical Z-score detector (Z = (x - mu) / max(sigma, min_std)).

    Preserves raw unfloored Z-score in metadata["raw_z_score"] for reproducible baseline comparison.
    NOTE: Z-score is a standardized deviation — NEVER a calibrated probability.
    """

    detector_type = DetectorType.ZSCORE
    version = "zscore-v1.1"

    def __init__(
        self,
        *,
        z_threshold: float = 3.0,
        window_minutes: int = 15,
        min_samples: int = 8,
        clip_outliers_iqr: bool = True,
        min_std_by_metric: dict[str, float] | None = None,
        min_abs_delta_by_metric: dict[str, float] | None = None,
        consecutive_required: int = 1,
        use_variance_floor: bool = True,
    ) -> None:
        self.z_threshold = z_threshold
        self.window_minutes = window_minutes
        self.min_samples = min_samples
        self.clip_outliers_iqr = clip_outliers_iqr
        self.min_std_by_metric = dict(DEFAULT_MIN_STD if min_std_by_metric is None else min_std_by_metric)
        self.min_abs_delta_by_metric = dict(
            DEFAULT_MIN_ABS_DELTA if min_abs_delta_by_metric is None else min_abs_delta_by_metric
        )
        self.consecutive_required = consecutive_required
        self.use_variance_floor = use_variance_floor
        self.validate_config()

    def validate_config(self) -> None:
        if self.z_threshold <= 0:
            raise ValueError("z_threshold must be > 0")
        if self.min_samples < 3:
            raise ValueError("min_samples must be >= 3")
        if self.consecutive_required < 1:
            raise ValueError("consecutive_required must be >= 1")

    def is_ready(self) -> tuple[bool, str]:
        return True, "ok"

    def metadata(self) -> dict[str, Any]:
        return {
            "detector_type": self.detector_type.value,
            "version": self.version,
            "z_threshold": self.z_threshold,
            "window_minutes": self.window_minutes,
            "min_samples": self.min_samples,
            "consecutive_required": self.consecutive_required,
            "use_variance_floor": self.use_variance_floor,
        }

    def detect(
        self,
        series: ExtractedFeatureSeries,
        *,
        service_criticality: str = "MEDIUM",
    ) -> DetectionResult:
        window_label = f"{self.window_minutes}m"
        if series.status != QualityStatus.VALID or not series.points or series.latest_value is None:
            return DetectionResult(
                service_name=series.service_name,
                metric_or_feature_key=series.feature_name,
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=series.status,
                observed_value=None,
                expected_value=None,
                expected_range=None,
                raw_score=None,
                threshold=self.z_threshold,
                severity=SeverityLevel.LOW,
                explanation=f"Skipped Z-score: data quality is {series.status.value}.",
                window_label=window_label,
                external_ref=series.external_ref,
            )

        # Exclude current observation from its own baseline (no self-leakage)
        history = [p.value for p in series.points[:-1] if p.value is not None]
        baseline = compute_rolling_baseline(
            service_name=series.service_name,
            metric_name=series.feature_name,
            history_values=history,
            window_minutes=self.window_minutes,
            min_samples=self.min_samples,
            window_start=series.points[0].observed_at,
            window_end=series.points[-2].observed_at if len(series.points) >= 2 else None,
            clip_outliers_iqr=self.clip_outliers_iqr,
        )

        if baseline.status != QualityStatus.VALID or baseline.mean is None or baseline.std is None:
            return DetectionResult(
                service_name=series.service_name,
                metric_or_feature_key=series.feature_name,
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=QualityStatus.INSUFFICIENT_DATA,
                observed_value=series.latest_value,
                expected_value=None,
                expected_range=None,
                raw_score=None,
                threshold=self.z_threshold,
                severity=SeverityLevel.LOW,
                explanation=f"Insufficient historical baseline ({len(history)}/{self.min_samples} prior points).",
                window_label=window_label,
                external_ref=series.external_ref,
            )

        current = series.latest_value
        delta = current - baseline.mean
        raw_z: float | None = (delta / baseline.std) if baseline.std > 0.0 else None

        # Pure constant baseline with zero delta
        if baseline.std == 0.0 and abs(delta) <= 1e-9:
            return DetectionResult(
                service_name=series.service_name,
                metric_or_feature_key=series.feature_name,
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=QualityStatus.VALID,
                observed_value=current,
                expected_value=baseline.mean,
                expected_range=f"{baseline.mean:.4g} (constant)",
                raw_score=0.0,
                threshold=self.z_threshold,
                severity=SeverityLevel.LOW,
                explanation=f"{series.feature_name}={current:.4g} matches constant baseline (std=0).",
                window_label=window_label,
                external_ref=series.external_ref,
                metadata={"baseline_count": baseline.count, "baseline_std": 0.0, "raw_z_score": 0.0},
            )

        min_std = self.min_std_by_metric.get(series.feature_name, 0.0) if self.use_variance_floor else 0.0
        min_delta = self.min_abs_delta_by_metric.get(series.feature_name, 0.0) if self.use_variance_floor else 0.0
        effective_std = max(baseline.std, min_std)

        if effective_std == 0.0:
            # Constant baseline with shift when variance floor is disabled (baseline comparison mode)
            return DetectionResult(
                service_name=series.service_name,
                metric_or_feature_key=series.feature_name,
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=QualityStatus.VALID,
                observed_value=current,
                expected_value=baseline.mean,
                expected_range=f"{baseline.mean:.4g} (constant)",
                raw_score=None,
                threshold=self.z_threshold,
                severity=SeverityLevel.LOW,
                explanation=f"{series.feature_name}={current:.4g} shifted from constant baseline mean={baseline.mean:.4g} (std=0).",
                window_label=window_label,
                external_ref=series.external_ref,
                metadata={"baseline_count": baseline.count, "baseline_std": 0.0, "constant_shift": True, "raw_z_score": None},
            )

        z = delta / effective_std
        one_sided_upper = series.feature_name in UPPER_ONLY_METRICS
        z_exceeded = (z >= self.z_threshold) if one_sided_upper else (abs(z) >= self.z_threshold)
        delta_meaningful = abs(delta) >= min_delta

        # Idle-to-active transition guard for request rate
        is_idle_wakeup = (
            self.use_variance_floor
            and series.feature_name == "http_request_rate"
            and baseline.mean <= 0.15
            and abs(delta) < min_delta
        )

        # Count trailing consecutive breaches using the same floored baseline
        consecutive = 0
        if self.consecutive_required > 1:
            for pt in reversed(series.points):
                if pt.value is None:
                    break
                pt_delta = pt.value - baseline.mean
                pt_z = pt_delta / effective_std
                pt_ok = (pt_z >= self.z_threshold) if one_sided_upper else (abs(pt_z) >= self.z_threshold)
                if pt_ok and abs(pt_delta) >= min_delta:
                    consecutive += 1
                else:
                    break
        else:
            consecutive = 1 if (z_exceeded and delta_meaningful) else 0

        is_anomaly = z_exceeded and delta_meaningful and (not is_idle_wakeup) and consecutive >= self.consecutive_required

        lo = baseline.mean - self.z_threshold * effective_std
        hi = baseline.mean + self.z_threshold * effective_std
        expected_range = f"<= {hi:.4g}" if one_sided_upper else f"[{lo:.4g}, {hi:.4g}]"

        if is_anomaly:
            sev, reasons = classify_severity(
                metric_name=series.feature_name,
                observed_value=current,
                z_score=z,
                consecutive_violations=consecutive,
                service_criticality=service_criticality,
            )
            explanation = (
                f"Z-score={z:.2f} (threshold={self.z_threshold:.2f}, mean={baseline.mean:.4g}, "
                f"eff_std={effective_std:.4g}, raw_std={baseline.std:.4g}, n={baseline.count}); "
                + "; ".join(reasons)
            )
        elif z_exceeded and not delta_meaningful:
            sev = SeverityLevel.LOW
            explanation = (
                f"Suppressed near-zero variance spike: |delta|={abs(delta):.4g} < min_abs_delta={min_delta:.4g} "
                f"(eff_z={z:.2f}, raw_std={baseline.std:.4g})."
            )
        elif is_idle_wakeup:
            sev = SeverityLevel.LOW
            explanation = f"Idle-to-active transition suppressed (mean={baseline.mean:.4g}, current={current:.4g})."
        else:
            sev = SeverityLevel.LOW
            explanation = (
                f"Z-score={z:.2f} within normal range (mean={baseline.mean:.4g}, eff_std={effective_std:.4g}, n={baseline.count})."
            )

        return DetectionResult(
            service_name=series.service_name,
            metric_or_feature_key=series.feature_name,
            detector_type=self.detector_type,
            detector_version=self.version,
            is_anomaly=is_anomaly,
            data_quality_status=QualityStatus.VALID,
            observed_value=current,
            expected_value=baseline.mean,
            expected_range=expected_range,
            raw_score=round(z, 4),
            threshold=self.z_threshold,
            severity=sev,
            explanation=explanation,
            window_label=window_label,
            external_ref=series.external_ref,
            metadata={
                "baseline_count": baseline.count,
                "baseline_std": round(baseline.std, 6),
                "effective_std": round(effective_std, 6),
                "raw_z_score": round(raw_z, 4) if raw_z is not None else None,
                "min_abs_delta": min_delta,
                "one_sided": one_sided_upper,
                "consecutive_violations": consecutive,
            },
        )
