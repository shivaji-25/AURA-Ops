from __future__ import annotations

from dataclasses import dataclass

_LEVEL_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
_RANK_LEVEL = {v: k for k, v in _LEVEL_RANK.items()}

_DATA_SENSITIVE_SERVICES = frozenset({"payment-service", "booking-service", "auth-service", "mysql-db"})
_PAYMENT_TERMS = ("payment", "charge", "refund", "settlement", "razorpay", "inv-03", "inv-04", "inv-10")
_BOOKING_INTEGRITY_TERMS = ("duplicate", "seat_lock", "overbook", "inv-01", "inv-02", "double booking")


@dataclass(frozen=True)
class SeverityClassification:
    """Server-side incident impact classification (distinct from action recovery risk)."""

    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    impact_score: float  # 0.0..1.0 heuristic score (not calibrated probability)
    customer_impact: str
    reasons: tuple[str, ...]
    requires_immediate_notification: bool
    requires_human_approval_floor: bool
    provenance: str = "RULE_BASED_HEURISTIC"


def classify_incident_severity(
    *,
    service_name: str,
    service_criticality: str = "MEDIUM",
    title: str = "",
    description: str = "",
    affected_services_count: int = 1,
    duration_minutes: float = 0.0,
    repeat_count: int = 1,
    service_down: bool = False,
    has_behavioral_violation: bool = False,
    behavioral_codes: tuple[str, ...] = (),
    diagnostic_uncertainty: float = 0.5,
) -> SeverityClassification:
    """Deterministic, documented impact-severity classification separate from recovery risk."""
    text_blob = f"{title} {description} {' '.join(behavioral_codes)}".lower()
    is_payment = service_name == "payment-service" or any(t in text_blob for t in _PAYMENT_TERMS)
    is_booking_integrity = has_behavioral_violation and (
        service_name == "booking-service" or any(t in text_blob for t in _BOOKING_INTEGRITY_TERMS)
    )
    is_mysql_down = service_name == "mysql-db" and service_down
    multi_down = affected_services_count >= 2 and service_down

    reasons: list[str] = []
    score = {"LOW": 0.15, "MEDIUM": 0.35, "HIGH": 0.62, "CRITICAL": 0.78}.get(service_criticality, 0.35)
    reasons.append(f"Base service criticality={service_criticality}.")

    if service_down:
        score += 0.22
        reasons.append(f"Service '{service_name}' confirmed unavailable.")
    if affected_services_count >= 2:
        score += min(0.25, 0.08 * affected_services_count)
        reasons.append(f"{affected_services_count} services affected.")
    if duration_minutes >= 15:
        score += 0.10
        reasons.append(f"Ongoing duration {duration_minutes:.1f} min.")
    if repeat_count >= 3:
        score += 0.10
        reasons.append(f"Repeated symptom ({repeat_count} occurrences).")
    if has_behavioral_violation:
        score += 0.15
        reasons.append(f"Behavioral rule violation ({', '.join(behavioral_codes) or 'unspecified'}).")
    if diagnostic_uncertainty >= 0.8:
        score += 0.04
        reasons.append("High diagnostic uncertainty.")

    # Hard impact floors matching the documented operational table.
    floor = "LOW"
    customer_impact = "Minimal direct customer impact; internal monitoring or transient symptom."

    if is_mysql_down or multi_down or is_booking_integrity or (is_payment and (service_down or has_behavioral_violation or "fail" in text_blob)):
        floor = "CRITICAL"
        if is_mysql_down:
            customer_impact = "All CineBook database-backed customer operations may be unavailable."
            reasons.append("CRITICAL floor: MySQL database unavailable.")
        elif multi_down:
            customer_impact = "Multiple CineBook microservices affected; broad customer outage risk."
            reasons.append("CRITICAL floor: multiple microservices down.")
        elif is_booking_integrity:
            customer_impact = "Data-integrity risk: duplicate or inconsistent ticket booking detected."
            reasons.append("CRITICAL floor: booking data integrity violation.")
        else:
            customer_impact = "Financial transaction risk: payment workflow failure or inconsistency."
            reasons.append("CRITICAL floor: payment/financial impact.")
    elif service_down and service_name in ("booking-service", "api-gateway", "auth-service"):
        floor = "HIGH"
        customer_impact = f"Customers may be unable to complete operations via {service_name}."
        reasons.append(f"HIGH floor: critical customer-facing service '{service_name}' unavailable.")
    elif has_behavioral_violation or (service_down and service_criticality in ("HIGH", "CRITICAL")):
        floor = "HIGH"
        customer_impact = f"Elevated customer or business-rule impact on {service_name}."
    elif "cpu" in text_blob or "slow" in text_blob or "latency" in text_blob or "memory" in text_blob or duration_minutes >= 5:
        floor = "MEDIUM"
        customer_impact = f"Potential performance degradation on {service_name}."

    score = round(min(1.0, max(0.0, score)), 4)
    if score >= 0.85:
        computed = "CRITICAL"
    elif score >= 0.65:
        computed = "HIGH"
    elif score >= 0.38:
        computed = "MEDIUM"
    else:
        computed = "LOW"

    final = _RANK_LEVEL[max(_LEVEL_RANK[computed], _LEVEL_RANK[floor])]
    return SeverityClassification(
        severity=final,
        impact_score=score,
        customer_impact=customer_impact,
        reasons=tuple(reasons),
        requires_immediate_notification=final in ("HIGH", "CRITICAL"),
        requires_human_approval_floor=final in ("HIGH", "CRITICAL") or service_name in _DATA_SENSITIVE_SERVICES,
    )
