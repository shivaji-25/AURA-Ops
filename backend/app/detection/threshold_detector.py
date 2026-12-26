from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import BaseDetector, DetectionResult, DetectorType, QualityStatus, SeverityLevel
from .feature_extractor import ExtractedFeatureSeries
from .severity import classify_severity


@dataclass(frozen=True)
class ThresholdRule:
    metric_name: str
    upper_warning: float | None = None
    upper_critical: float | None = None
    lower_warning: float | None = None
    lower_critical: float | None = None
    recovery_margin: float = 0.0
    consecutive_required: int = 2
    cooldown_sec: int = 300
    service_override: str | None = None


# Configurable initial engineering rules (NOT claimed as experimentally validated thresholds!)
DEFAULT_THRESHOLD_RULES: list[ThresholdRule] = [
    ThresholdRule(metric_name="process_cpu_usage", upper_warning=0.75, upper_critical=0.90, consecutive_required=2),
    ThresholdRule(metric_name="http_error_ratio", upper_warning=0.05, upper_critical=0.15, consecutive_required=2),
    ThresholdRule(metric_name="http_latency_p95", upper_warning=1.5, upper_critical=3.0, consecutive_required=2),
    ThresholdRule(metric_name="db_pool_utilization", upper_warning=0.80, upper_critical=0.95, consecutive_required=2),
    ThresholdRule(metric_name="jvm_threads_live", upper_warning=180.0, upper_critical=250.0, consecutive_required=2),
]


class StaticThresholdDetector(BaseDetector):
    detector_type = DetectorType.THRESHOLD
    version = "threshold-v1.0"

    def __init__(self, rules: list[ThresholdRule] | None = None) -> None:
        self.rules = rules if rules is not None else list(DEFAULT_THRESHOLD_RULES)
        self.validate_config()

    def validate_config(self) -> None:
        for r in self.rules:
            if r.consecutive_required < 1:
                raise ValueError(f"consecutive_required must be >= 1 for {r.metric_name}")
            if r.upper_warning is not None and r.upper_critical is not None and r.upper_critical < r.upper_warning:
                raise ValueError(f"upper_critical must be >= upper_warning for {r.metric_name}")
            if r.lower_warning is not None and r.lower_critical is not None and r.lower_critical > r.lower_warning:
                raise ValueError(f"lower_critical must be <= lower_warning for {r.metric_name}")

    def is_ready(self) -> tuple[bool, str]:
        return (bool(self.rules), "ok" if self.rules else "no threshold rules configured")

    def metadata(self) -> dict[str, Any]:
        return {
            "detector_type": self.detector_type.value,
            "version": self.version,
            "rule_count": len(self.rules),
        }

    def _rule_for(self, service_name: str, metric_name: str) -> ThresholdRule | None:
        specific = [r for r in self.rules if r.service_override == service_name and r.metric_name == metric_name]
        if specific:
            return specific[0]
        generic = [r for r in self.rules if r.service_override is None and r.metric_name == metric_name]
        return generic[0] if generic else None

    @staticmethod
    def _is_breached(value: float, rule: ThresholdRule) -> tuple[bool, str | None, float | None]:
        if rule.upper_critical is not None and value >= rule.upper_critical:
            return True, "upper_critical", rule.upper_critical
        if rule.upper_warning is not None and value >= rule.upper_warning:
            return True, "upper_warning", rule.upper_warning
        if rule.lower_critical is not None and value <= rule.lower_critical:
            return True, "lower_critical", rule.lower_critical
        if rule.lower_warning is not None and value <= rule.lower_warning:
            return True, "lower_warning", rule.lower_warning
        return False, None, None

    def detect(
        self,
        series: ExtractedFeatureSeries,
        *,
        service_criticality: str = "MEDIUM",
        window_label: str = "30m",
    ) -> DetectionResult | None:
        rule = self._rule_for(series.service_name, series.feature_name)
        if rule is None:
            return None

        if series.status != QualityStatus.VALID or not series.points or series.latest_value is None:
            return DetectionResult(
                service_name=series.service_name,
                metric_or_feature_key=series.feature_name,
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=series.status,
                observed_value=None,
                expected_value=rule.upper_warning or rule.lower_warning,
                expected_range=f"<= {rule.upper_warning}" if rule.upper_warning is not None else None,
                raw_score=None,
                threshold=rule.upper_critical or rule.upper_warning,
                severity=SeverityLevel.LOW,
                explanation=f"Skipped threshold evaluation: data quality is {series.status.value}.",
                window_label=window_label,
                external_ref=series.external_ref,
            )

        # Count trailing consecutive breaches to suppress short transient spikes
        consecutive = 0
        for pt in reversed(series.points):
            if pt.value is None:
                break
            breached_pt, _, _ = self._is_breached(pt.value, rule)
            if breached_pt:
                consecutive += 1
            else:
                break

        latest_val = series.latest_value
        breached_now, breach_kind, breach_limit = self._is_breached(latest_val, rule)
        is_anomaly = breached_now and consecutive >= rule.consecutive_required

        if is_anomaly:
            sev, reasons = classify_severity(
                metric_name=series.feature_name,
                observed_value=latest_val,
                critical_threshold=rule.upper_critical,
                warning_threshold=rule.upper_warning,
                consecutive_violations=consecutive,
                service_criticality=service_criticality,
            )
            explanation = f"Threshold breach ({breach_kind}): " + "; ".join(reasons)
        else:
            sev = SeverityLevel.LOW
            if breached_now:
                explanation = (
                    f"{series.feature_name}={latest_val:.4g} breached {breach_kind} ({breach_limit}) "
                    f"for {consecutive}/{rule.consecutive_required} consecutive sample(s); awaiting persistence."
                )
            else:
                explanation = f"{series.feature_name}={latest_val:.4g} is within configured threshold bounds."

        return DetectionResult(
            service_name=series.service_name,
            metric_or_feature_key=series.feature_name,
            detector_type=self.detector_type,
            detector_version=self.version,
            is_anomaly=is_anomaly,
            data_quality_status=QualityStatus.VALID,
            observed_value=latest_val,
            expected_value=rule.upper_warning or rule.lower_warning,
            expected_range=f"<= {rule.upper_warning}" if rule.upper_warning is not None else f">= {rule.lower_warning}",
            raw_score=float(latest_val / breach_limit) if (breach_limit and breach_limit != 0) else None,
            threshold=breach_limit or rule.upper_warning or rule.lower_warning,
            severity=sev,
            explanation=explanation,
            window_label=window_label,
            external_ref=series.external_ref,
            metadata={"consecutive_violations": consecutive, "consecutive_required": rule.consecutive_required},
        )
