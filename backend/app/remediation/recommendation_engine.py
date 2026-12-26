from __future__ import annotations

import uuid
from dataclasses import dataclass

from ..rca.dependency_graph import ServiceDependencyGraph
from .action_registry import RecoveryActionDef, RecoveryActionRegistry
from .blast_radius import BlastRadiusResult, analyze_blast_radius
from .risk_assessment import RiskAssessmentResult, assess_risk
from .safety_policy import PolicyDecision, PolicyEvaluationResult, evaluate_safety_policy

_SENSITIVE_SERVICES = frozenset({"payment-service", "booking-service", "auth-service", "mysql-db"})


@dataclass(frozen=True)
class RecommendationContext:
    incident_id: int
    target_service: str
    service_criticality: str = "MEDIUM"
    top_cause_category: str = "UNKNOWN_CAUSE"
    rca_analysis_id: str | None = None
    evidence_coverage: float = 0.0
    normalized_entropy: float = 1.0
    has_behavioral_violation: bool = False
    behavioral_invariant_codes: tuple[str, ...] = ()
    supporting_evidence_refs: tuple[str, ...] = ()
    prior_failed_attempts: int = 0
    authorized_role: bool = True
    cooldown_satisfied: bool = True
    retry_budget_available: bool = True


@dataclass(frozen=True)
class RecommendationResult:
    recommendation_uid: str
    incident_id: int
    rca_analysis_id: str | None
    target_service: str
    action_code: str
    status: str  # "RECOMMENDED" | "ADDITIONAL_DIAGNOSIS_REQUIRED" | "MANUAL_REVIEW_REQUIRED" | "INSUFFICIENT_EVIDENCE"
    explanation: str
    supporting_evidence_refs: tuple[str, ...]
    required_additional_evidence: tuple[str, ...]
    risk: RiskAssessmentResult
    blast_radius: BlastRadiusResult
    policy: PolicyEvaluationResult
    approval_required: bool


def recommend_recovery(
    ctx: RecommendationContext,
    *,
    registry: RecoveryActionRegistry | None = None,
    graph: ServiceDependencyGraph | None = None,
) -> RecommendationResult:
    """Generate explainable, policy-checked, simulation-only recovery recommendations."""
    reg = registry or RecoveryActionRegistry()
    uid = f"REC-{uuid.uuid4().hex[:12].upper()}"
    blast = analyze_blast_radius(graph, ctx.target_service)
    data_sensitive = ctx.target_service in _SENSITIVE_SERVICES

    # Select candidate action (never blindly executes top RCA hypothesis!)
    if ctx.top_cause_category in ("UNKNOWN_CAUSE", "") or ctx.rca_analysis_id is None:
        action = reg.get("COLLECT_ADDITIONAL_EVIDENCE")
        status = "ADDITIONAL_DIAGNOSIS_REQUIRED"
        missing_ev = ("rca_analysis", "active_diagnostic_probes")
        explanation = "Root cause is unknown or lacks RCA analysis; collect additional read-only evidence first."
    elif ctx.top_cause_category in ("TX_ROLLBACK_STATE_LOSS", "CROSS_SERVICE_TX_MISMATCH", "DATA_CONSISTENCY_VIOLATION", "SETTLEMENT_OVERPAYMENT_RISK"):
        action = reg.get("ESCALATE_TO_OPERATOR")
        status = "MANUAL_REVIEW_REQUIRED"
        missing_ev = ("approved_ro_db_view", "manual_reconciliation")
        explanation = f"Sensitive business/data inconsistency ({ctx.top_cause_category}) escalated for manual operator investigation."
    elif ctx.evidence_coverage < 0.25:
        action = reg.get("COLLECT_ADDITIONAL_EVIDENCE")
        status = "INSUFFICIENT_EVIDENCE"
        missing_ev = ("metrics_or_logs", "behavioral_invariants")
        explanation = f"Evidence coverage ({ctx.evidence_coverage:.2f}) is too low to recommend automated recovery."
    else:
        matched = [a for a in reg.list_all(enabled_only=True) if ctx.top_cause_category in a.applicable_categories and a.action_code not in ("ESCALATE_TO_OPERATOR", "RECOMMEND_MANUAL_INVESTIGATION")]
        action = matched[0] if matched else reg.get("RECOMMEND_MANUAL_INVESTIGATION")
        status = "RECOMMENDED"
        missing_ev = ("approved_ro_db_view",) if ctx.has_behavioral_violation else ()
        explanation = (
            f"Proposed simulation-only action '{action.action_code}' for correlated category "
            f"'{ctx.top_cause_category}' (heuristic belief, NOT calibrated probability)."
        )

    assert action is not None
    risk = assess_risk(
        action,
        service_criticality=ctx.service_criticality,
        evidence_coverage=ctx.evidence_coverage,
        normalized_entropy=ctx.normalized_entropy,
        blast_radius_count=blast.affected_count,
        has_behavioral_violation=ctx.has_behavioral_violation,
        prior_failed_attempts=ctx.prior_failed_attempts,
        data_sensitive=data_sensitive,
    )
    policy = evaluate_safety_policy(
        action=action,
        risk=risk,
        blast=blast,
        authorized_role=ctx.authorized_role,
        incident_valid=ctx.incident_id > 0,
        target_valid=bool(ctx.target_service),
        has_rca_analysis=ctx.rca_analysis_id is not None,
        evidence_coverage=ctx.evidence_coverage,
        approval_valid=False,
        cooldown_satisfied=ctx.cooldown_satisfied,
        retry_budget_available=ctx.retry_budget_available,
    )
    approval_req = action.approval_required or policy.decision in (
        PolicyDecision.APPROVAL_REQUIRED,
        PolicyDecision.ESCALATION_REQUIRED,
    )
    return RecommendationResult(
        recommendation_uid=uid,
        incident_id=ctx.incident_id,
        rca_analysis_id=ctx.rca_analysis_id,
        target_service=ctx.target_service,
        action_code=action.action_code,
        status=status,
        explanation=explanation,
        supporting_evidence_refs=ctx.supporting_evidence_refs,
        required_additional_evidence=missing_ev,
        risk=risk,
        blast_radius=blast,
        policy=policy,
        approval_required=approval_req,
    )
