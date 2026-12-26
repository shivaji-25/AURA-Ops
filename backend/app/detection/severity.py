from __future__ import annotations

from dataclasses import dataclass

from .base import DetectionResult, SeverityLevel


def classify_severity(
    *,
    metric_name: str,
    observed_value: float | None,
    critical_threshold: float | None = None,
    warning_threshold: float | None = None,
    z_score: float | None = None,
    consecutive_violations: int = 1,
    service_criticality: str = "MEDIUM",
) -> tuple[SeverityLevel, list[str]]:
    """Explainable rule-based severity classification (no unverified business impact claims)."""
    reasons: list[str] = []
    score = 0

    if critical_threshold is not None and observed_value is not None and observed_value >= critical_threshold:
        score += 3
        reasons.append(f"{metric_name}={observed_value:.4g} >= critical limit {critical_threshold:.4g}")
    elif warning_threshold is not None and observed_value is not None and observed_value >= warning_threshold:
        score += 1
        reasons.append(f"{metric_name}={observed_value:.4g} >= warning limit {warning_threshold:.4g}")

    if z_score is not None:
        abs_z = abs(z_score)
        if abs_z >= 5.0:
            score += 3
            reasons.append(f"|Z|={abs_z:.2f} >= 5.0 (extreme deviation)")
        elif abs_z >= 4.0:
            score += 2
            reasons.append(f"|Z|={abs_z:.2f} >= 4.0")
        elif abs_z >= 3.0:
            score += 1
            reasons.append(f"|Z|={abs_z:.2f} >= 3.0")

    if consecutive_violations >= 3:
        score += 1
        reasons.append(f"persisted for {consecutive_violations} consecutive observations")

    if service_criticality.upper() == "CRITICAL" and score >= 2:
        score += 1
        reasons.append("service criticality tier is CRITICAL")

    if score >= 4:
        return SeverityLevel.CRITICAL, reasons
    if score == 3:
        return SeverityLevel.HIGH, reasons
    if score == 2:
        return SeverityLevel.MEDIUM, reasons
    return SeverityLevel.LOW, reasons or ["mild or single-detector deviation"]


@dataclass(frozen=True)
class PolicyDecision:
    flagged: bool
    agreeing_detectors: list[str]
    disagreeing_detectors: list[str]
    reason: str


def evaluate_combined_policy(
    results: list[DetectionResult],
    *,
    min_agreeing_detectors: int = 1,
) -> PolicyDecision:
    """Explicit configurable decision policy preserving independent detector disagreements."""
    valid_results = [r for r in results if r.data_quality_status.value == "VALID"]
    agreeing = sorted({r.detector_type.value for r in valid_results if r.is_anomaly})
    disagreeing = sorted({r.detector_type.value for r in valid_results if not r.is_anomaly})
    flagged = len(agreeing) >= min_agreeing_detectors
    if flagged:
        reason = f"{len(agreeing)} detector(s) flagged anomaly ({', '.join(agreeing)}); threshold={min_agreeing_detectors}"
    else:
        reason = f"{len(agreeing)}/{min_agreeing_detectors} detectors flagged anomaly"
    return PolicyDecision(
        flagged=flagged,
        agreeing_detectors=agreeing,
        disagreeing_detectors=disagreeing,
        reason=reason,
    )
