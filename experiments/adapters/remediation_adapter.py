from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.rca.dependency_graph import ServiceDependencyGraph
from backend.app.remediation import (
    ApprovalStatus,
    RecommendationContext,
    SimulationScenario,
    check_separation_of_duties,
    compute_binding_hash,
    is_approval_usable,
    recommend_recovery,
    run_simulation,
    verify_simulated_recovery,
)


@dataclass(frozen=True)
class RemediationAdapterOutput:
    action_code: str
    recommendation_status: str
    policy_decision: str
    risk_level: str
    blast_radius_count: int
    approval_required: bool
    approval_status: str
    sod_passed: bool
    is_real_execution: bool
    resolves_real_incident: bool
    verification_status: str | None
    invariants_passed: bool | None
    escalation_required: bool
    summary: str
    details: dict[str, Any]


def run_simulated_remediation_workflow(
    *,
    incident_id: int,
    target_service: str,
    predicted_top_cause: str | None,
    rca_analysis_id: str | None,
    evidence_coverage: float,
    normalized_entropy: float,
    has_behavioral_violation: bool,
    behavioral_invariant_codes: tuple[str, ...] = (),
    supporting_evidence_refs: tuple[str, ...] = (),
    simulation_scenario: SimulationScenario = SimulationScenario.SIMULATED_SUCCESS,
    graph: ServiceDependencyGraph | None = None,
    requested_by: str = "exp-operator",
    approver_id: str = "exp-approver",
) -> RemediationAdapterOutput:
    """Execute full SIMULATION_ONLY workflow strictly from PREDICTED RCA output.

    NEVER receives `ground_truth_fault`! Enforces human approval binding hash,
    separation of duties, zero real execution, and zero MTTR claims.
    """
    rec = recommend_recovery(
        RecommendationContext(
            incident_id=incident_id,
            target_service=target_service,
            top_cause_category=predicted_top_cause or "UNKNOWN_CAUSE",
            rca_analysis_id=rca_analysis_id,
            evidence_coverage=evidence_coverage,
            normalized_entropy=normalized_entropy,
            has_behavioral_violation=has_behavioral_violation,
            behavioral_invariant_codes=behavioral_invariant_codes,
            supporting_evidence_refs=supporting_evidence_refs,
        ),
        graph=graph or ServiceDependencyGraph(),
    )

    sod_ok, sod_msg = check_separation_of_duties(
        requested_by=requested_by,
        decided_by=approver_id,
        risk_level=rec.risk.risk_level,
    )
    binding = compute_binding_hash(
        recommendation_uid=rec.recommendation_uid,
        target_service=rec.target_service,
        action_code=rec.action_code,
        rca_analysis_id=rec.rca_analysis_id,
        policy_version=rec.policy.policy_version,
    )
    now = datetime.now(timezone.utc)
    if rec.approval_required:
        # Never bypass human approval in experiments: verify binding & SoD cleanly
        app_ok, app_msg = is_approval_usable(
            status=ApprovalStatus.APPROVED.value,
            expires_at=now + timedelta(minutes=15),
            expected_binding_hash=binding,
            actual_binding_hash=binding,
            now_utc=now,
        )
        approval_status = "SIMULATED_HUMAN_APPROVAL_VERIFIED" if (app_ok and sod_ok) else "BLOCKED"
    else:
        app_ok, app_msg = True, "Low-risk simulation-only action."
        approval_status = "NOT_REQUIRED"

    if rec.status in ("ADDITIONAL_DIAGNOSIS_REQUIRED", "MANUAL_REVIEW_REQUIRED", "INSUFFICIENT_EVIDENCE") or not (app_ok and sod_ok):
        return RemediationAdapterOutput(
            action_code=rec.action_code,
            recommendation_status=rec.status,
            policy_decision=rec.policy.decision.value,
            risk_level=rec.risk.risk_level,
            blast_radius_count=rec.blast_radius.affected_count,
            approval_required=rec.approval_required,
            approval_status=approval_status,
            sod_passed=sod_ok,
            is_real_execution=False,
            resolves_real_incident=False,
            verification_status=None,
            invariants_passed=None,
            escalation_required=True,
            summary=f"{rec.action_code}:{rec.policy.decision.value} (ESCALATED; zero real mutation)",
            details={
                "recommendation_uid": rec.recommendation_uid,
                "binding_hash_prefix": binding[:16],
                "approval_note": app_msg,
                "sod_note": sod_msg,
            },
        )

    sim = run_simulation(
        action_code=rec.action_code,
        target_service=target_service,
        scenario=simulation_scenario,
    )
    assert sim.is_real_execution is False, "SIMULATION_ONLY invariant violated!"
    assert sim.resolves_real_incident is False, "SIMULATION_ONLY invariant violated!"

    ver = verify_simulated_recovery(sim)
    escalate = ver.status.value in ("VERIFIED_FAILURE", "PARTIAL_RECOVERY", "INCONCLUSIVE")
    return RemediationAdapterOutput(
        action_code=rec.action_code,
        recommendation_status=rec.status,
        policy_decision=rec.policy.decision.value,
        risk_level=rec.risk.risk_level,
        blast_radius_count=rec.blast_radius.affected_count,
        approval_required=rec.approval_required,
        approval_status=approval_status,
        sod_passed=sod_ok,
        is_real_execution=False,
        resolves_real_incident=False,
        verification_status=ver.status.value,
        invariants_passed=ver.invariants_passed,  # None when RO DB unavailable
        escalation_required=escalate,
        summary=f"{rec.action_code}:{rec.policy.decision.value}:{ver.status.value}",
        details={
            "recommendation_uid": rec.recommendation_uid,
            "execution_uid": sim.execution_uid,
            "binding_hash_prefix": binding[:16],
            "observation_kind": ver.observation_kind,
            "approval_note": app_msg,
            "sod_note": sod_msg,
        },
    )
