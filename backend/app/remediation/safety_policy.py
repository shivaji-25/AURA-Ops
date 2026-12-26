from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .action_registry import ExecutionMode, RecoveryActionDef
from .blast_radius import BlastRadiusResult
from .risk_assessment import RiskAssessmentResult


class PolicyDecision(StrEnum):
    ALLOWED_FOR_SIMULATION = "ALLOWED_FOR_SIMULATION"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    DENIED = "DENIED"
    ESCALATION_REQUIRED = "ESCALATION_REQUIRED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


@dataclass(frozen=True)
class PolicyEvaluationResult:
    decision: PolicyDecision
    policy_version: str
    passed_checks: tuple[str, ...]
    failed_checks: tuple[str, ...]
    reason: str


def evaluate_safety_policy(
    *,
    action: RecoveryActionDef | None,
    risk: RiskAssessmentResult,
    blast: BlastRadiusResult,
    authorized_role: bool,
    incident_valid: bool,
    target_valid: bool,
    has_rca_analysis: bool,
    evidence_coverage: float,
    approval_valid: bool,
    cooldown_satisfied: bool,
    retry_budget_available: bool,
    audit_available: bool = True,
    policy_version: str = "policy-v1.0",
) -> PolicyEvaluationResult:
    """Default-deny safety policy enforcing all 16 remediation gate checks."""
    passed: list[str] = []
    failed: list[str] = []

    if action is None:
        return PolicyEvaluationResult(
            PolicyDecision.DENIED, policy_version, (), ("registered_action",), "Action is not registered."
        )
    passed.append("registered_action")

    if not action.is_enabled:
        return PolicyEvaluationResult(
            PolicyDecision.DENIED, policy_version, tuple(passed), ("enabled_action",), f"Action '{action.action_code}' is disabled."
        )
    passed.append("enabled_action")

    if action.execution_mode != ExecutionMode.SIMULATION_ONLY:
        return PolicyEvaluationResult(
            PolicyDecision.DENIED, policy_version, tuple(passed), ("simulation_only",), "Phase 9 authorizes SIMULATION_ONLY."
        )
    passed.append("simulation_only")

    for name, ok in (
        ("authorized_user", authorized_role),
        ("valid_incident", incident_valid),
        ("valid_target", target_valid),
        ("audit_available", audit_available),
        ("cooldown_satisfied", cooldown_satisfied),
        ("retry_budget_available", retry_budget_available),
    ):
        (passed if ok else failed).append(name)

    if not authorized_role:
        return PolicyEvaluationResult(PolicyDecision.DENIED, policy_version, tuple(passed), tuple(failed), "Caller role not authorized.")
    if not incident_valid or not target_valid:
        return PolicyEvaluationResult(PolicyDecision.DENIED, policy_version, tuple(passed), tuple(failed), "Invalid incident or target service.")
    if not audit_available:
        return PolicyEvaluationResult(PolicyDecision.DENIED, policy_version, tuple(passed), tuple(failed), "Audit logging unavailable (fail-closed).")
    if not retry_budget_available:
        return PolicyEvaluationResult(PolicyDecision.ESCALATION_REQUIRED, policy_version, tuple(passed), tuple(failed), "Retry budget exhausted; escalate to operator.")
    if not cooldown_satisfied:
        return PolicyEvaluationResult(PolicyDecision.DENIED, policy_version, tuple(passed), tuple(failed), "Action cooldown has not elapsed.")

    if action.action_code in ("RECOMMEND_MANUAL_INVESTIGATION", "COLLECT_ADDITIONAL_EVIDENCE", "NO_ACTION"):
        passed.append("advisory_action")
        return PolicyEvaluationResult(
            PolicyDecision.ALLOWED_FOR_SIMULATION, policy_version, tuple(passed), tuple(failed), "Safe read-only/advisory action."
        )

    if action.action_code == "ESCALATE_TO_OPERATOR":
        return PolicyEvaluationResult(
            PolicyDecision.ESCALATION_REQUIRED, policy_version, tuple(passed), tuple(failed), "Human operator escalation required."
        )

    if not has_rca_analysis or evidence_coverage < 0.25:
        failed.append("adequate_evidence")
        return PolicyEvaluationResult(
            PolicyDecision.INSUFFICIENT_EVIDENCE, policy_version, tuple(passed), tuple(failed),
            "Insufficient RCA/evidence coverage for automated simulation progression.",
        )
    passed.append("adequate_evidence")

    if blast.status == "UNKNOWN_BLAST_RADIUS" or blast.affected_count > action.max_blast_radius_nodes:
        failed.append("acceptable_blast_radius")
        return PolicyEvaluationResult(
            PolicyDecision.ESCALATION_REQUIRED, policy_version, tuple(passed), tuple(failed),
            f"Blast radius ({blast.status}, {blast.affected_count}) exceeds limit ({action.max_blast_radius_nodes}).",
        )
    passed.append("acceptable_blast_radius")

    if risk.risk_level == "CRITICAL":
        failed.append("acceptable_risk")
        return PolicyEvaluationResult(
            PolicyDecision.ESCALATION_REQUIRED, policy_version, tuple(passed), tuple(failed),
            "CRITICAL risk action must be escalated to a human operator.",
        )
    passed.append("acceptable_risk")

    if not action.verification_criteria:
        failed.append("verification_criteria")
        return PolicyEvaluationResult(PolicyDecision.DENIED, policy_version, tuple(passed), tuple(failed), "Missing verification criteria.")
    passed.append("verification_criteria")

    if action.approval_required and not approval_valid:
        failed.append("valid_approval")
        return PolicyEvaluationResult(
            PolicyDecision.APPROVAL_REQUIRED, policy_version, tuple(passed), tuple(failed),
            f"Human approval required before simulating '{action.action_code}'.",
        )
    passed.append("valid_approval")

    return PolicyEvaluationResult(
        PolicyDecision.ALLOWED_FOR_SIMULATION, policy_version, tuple(passed), tuple(failed),
        "All safety policy checks passed for SIMULATION_ONLY execution.",
    )
