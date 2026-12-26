from __future__ import annotations

from .base import AnomalyKind, EvaluationStatus


def classify_anomaly_kind(
    *,
    eval_status: EvaluationStatus,
    infrastructure_status: str,
    http_status: int | None = None,
) -> AnomalyKind | None:
    """Distinguish BEHAVIORAL_ANOMALY vs COMBINED_ANOMALY vs OPERATIONAL_ANOMALY."""
    if eval_status != EvaluationStatus.FAILED:
        return AnomalyKind.OPERATIONAL_ANOMALY if infrastructure_status == "DEGRADED" else None
    if infrastructure_status == "DEGRADED":
        return AnomalyKind.COMBINED_ANOMALY
    # HTTP 200 (or normal/unknown infra) with a confirmed business invariant failure = BEHAVIORAL_ANOMALY!
    _ = http_status
    return AnomalyKind.BEHAVIORAL_ANOMALY


def derive_behavioral_severity(
    *,
    base_severity: str,
    is_baseline_known_defect: bool,
    anomaly_kind: AnomalyKind | None,
) -> str:
    """Never escalate every behavioral violation to CRITICAL outage automatically."""
    if base_severity not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
        return "MEDIUM"
    if is_baseline_known_defect and base_severity == "CRITICAL":
        return "HIGH"
    if anomaly_kind == AnomalyKind.COMBINED_ANOMALY and base_severity == "MEDIUM":
        return "HIGH"
    return base_severity
