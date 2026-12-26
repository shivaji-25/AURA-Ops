from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .action_registry import RecoveryActionDef, Reversibility
from .verification_engine import VerificationResult, VerificationStatus


class RollbackEscalationOutcome(StrEnum):
    NONE = "NONE"
    ROLLBACK_RECOMMENDED = "ROLLBACK_RECOMMENDED"
    SIMULATED_ROLLBACK_COMPLETED = "SIMULATED_ROLLBACK_COMPLETED"
    SIMULATED_ROLLBACK_FAILED = "SIMULATED_ROLLBACK_FAILED"
    MANUAL_INTERVENTION_REQUIRED = "MANUAL_INTERVENTION_REQUIRED"
    ESCALATED = "ESCALATED"


@dataclass(frozen=True)
class RollbackPlanResult:
    outcome: RollbackEscalationOutcome
    rollback_action_code: str | None
    summary: str


def evaluate_rollback_or_escalation(
    action: RecoveryActionDef,
    verification: VerificationResult,
    *,
    retry_exhausted: bool = False,
    simulate_rollback_failure: bool = False,
) -> RollbackPlanResult:
    """Determine simulated rollback or human escalation (never executes real rollback commands)."""
    if verification.status == VerificationStatus.VERIFIED_SUCCESS:
        return RollbackPlanResult(
            RollbackEscalationOutcome.NONE,
            None,
            "Simulated verification succeeded; no rollback triggered.",
        )
    if retry_exhausted:
        return RollbackPlanResult(
            RollbackEscalationOutcome.ESCALATED,
            "ESCALATE_TO_OPERATOR",
            "Retry budget exhausted; escalated to human operator to prevent recovery loops.",
        )
    if verification.status in (VerificationStatus.INCONCLUSIVE, VerificationStatus.INSUFFICIENT_EVIDENCE):
        return RollbackPlanResult(
            RollbackEscalationOutcome.MANUAL_INTERVENTION_REQUIRED,
            None,
            "Verification inconclusive/insufficient; manual operator review required.",
        )
    if action.reversibility == Reversibility.IRREVERSIBLE or not action.rollback_action_code:
        return RollbackPlanResult(
            RollbackEscalationOutcome.ESCALATED,
            "ESCALATE_TO_OPERATOR",
            f"Action '{action.action_code}' is not reversible; escalated to human operator.",
        )
    if simulate_rollback_failure:
        return RollbackPlanResult(
            RollbackEscalationOutcome.SIMULATED_ROLLBACK_FAILED,
            action.rollback_action_code,
            f"[SIMULATION_ONLY] Simulated rollback via '{action.rollback_action_code}' failed; escalated.",
        )
    return RollbackPlanResult(
        RollbackEscalationOutcome.SIMULATED_ROLLBACK_COMPLETED,
        action.rollback_action_code,
        f"[SIMULATION_ONLY] Simulated rollback plan '{action.rollback_action_code}' completed cleanly.",
    )
