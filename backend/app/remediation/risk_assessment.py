from __future__ import annotations

from dataclasses import dataclass

from .action_registry import RecoveryActionDef, Reversibility


@dataclass(frozen=True)
class RiskAssessmentResult:
    risk_level: str  # "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"
    risk_score: float  # 0.0..1.0 (engineering assumption, not calibrated probability)
    factors: dict[str, float]
    reasons: tuple[str, ...]
    provenance: str = "HEURISTIC_ASSUMPTION"


_CRITICALITY_SCORE = {"LOW": 0.15, "MEDIUM": 0.40, "HIGH": 0.70, "CRITICAL": 0.95}
_ACTION_BASE_RISK = {"LOW": 0.15, "MEDIUM": 0.45, "HIGH": 0.75, "CRITICAL": 0.95}


def assess_risk(
    action: RecoveryActionDef,
    *,
    service_criticality: str = "MEDIUM",
    evidence_coverage: float = 0.0,
    normalized_entropy: float = 1.0,
    blast_radius_count: int = 1,
    has_behavioral_violation: bool = False,
    prior_failed_attempts: int = 0,
    data_sensitive: bool = False,
) -> RiskAssessmentResult:
    """Deterministic, explainable risk model (engineering assumptions pending Phase 11/12 calibration)."""
    f_crit = _CRITICALITY_SCORE.get(service_criticality, 0.70)
    f_act = _ACTION_BASE_RISK.get(action.risk_level, 0.75)
    f_unc = max(0.0, min(1.0, normalized_entropy))
    f_ev_gap = max(0.0, min(1.0, 1.0 - evidence_coverage))
    f_rev = 0.0 if action.reversibility == Reversibility.REVERSIBLE else (0.5 if action.reversibility == Reversibility.PARTIALLY_REVERSIBLE else 1.0)
    f_blast = min(1.0, blast_radius_count / 6.0)
    f_retry = min(1.0, prior_failed_attempts * 0.35)

    score = round(
        min(
            1.0,
            0.22 * f_act
            + 0.18 * f_crit
            + 0.16 * f_unc
            + 0.14 * f_ev_gap
            + 0.12 * f_rev
            + 0.10 * f_blast
            + 0.08 * f_retry
            + (0.10 if data_sensitive else 0.0)
            + (0.06 if has_behavioral_violation else 0.0),
        ),
        4,
    )

    reasons: list[str] = []
    if action.reversibility == Reversibility.IRREVERSIBLE:
        reasons.append("Action is irreversible.")
    if data_sensitive:
        reasons.append("Targets payment/booking/auth sensitive workflow.")
    if normalized_entropy >= 0.75:
        reasons.append(f"High diagnostic uncertainty (norm_entropy={normalized_entropy:.2f}).")
    if evidence_coverage < 0.5:
        reasons.append(f"Incomplete evidence coverage ({evidence_coverage:.2f}).")
    if prior_failed_attempts > 0:
        reasons.append(f"{prior_failed_attempts} prior unsuccessful attempt(s).")
    if has_behavioral_violation:
        reasons.append("Confirmed behavioral invariant violation present.")

    # Hard safety floor: sensitive or irreversible actions can never be LOW risk.
    if score >= 0.75 or (data_sensitive and action.action_code not in ("RECOMMEND_MANUAL_INVESTIGATION", "COLLECT_ADDITIONAL_EVIDENCE", "NO_ACTION")):
        level = "CRITICAL" if (score >= 0.85 or (action.reversibility == Reversibility.IRREVERSIBLE and data_sensitive)) else "HIGH"
    elif score >= 0.45:
        level = "MEDIUM"
    else:
        level = "LOW"

    return RiskAssessmentResult(
        risk_level=level,
        risk_score=score,
        factors={
            "action_base": round(f_act, 4),
            "service_criticality": round(f_crit, 4),
            "diagnostic_uncertainty": round(f_unc, 4),
            "evidence_gap": round(f_ev_gap, 4),
            "reversibility": round(f_rev, 4),
            "blast_radius": round(f_blast, 4),
            "prior_failures": round(f_retry, 4),
        },
        reasons=tuple(reasons) or ("Standard bounded simulation risk profile.",),
    )
