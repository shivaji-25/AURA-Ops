from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .simulation_engine import SimulatedExecutionResult


class VerificationStatus(StrEnum):
    VERIFIED_SUCCESS = "VERIFIED_SUCCESS"
    VERIFIED_FAILURE = "VERIFIED_FAILURE"
    PARTIAL_RECOVERY = "PARTIAL_RECOVERY"
    INCONCLUSIVE = "INCONCLUSIVE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    observation_kind: str  # Always "SIMULATED_VERIFICATION" in Phase 9
    health_check_passed: bool | None
    metrics_stable: bool | None
    invariants_passed: bool | None  # Never True when RO DB views are missing!
    details: dict[str, object]
    summary: str


def verify_simulated_recovery(sim: SimulatedExecutionResult) -> VerificationResult:
    """Evaluate strictly simulated post-recovery state (never confuses missing invariants with pass)."""
    post = sim.simulated_post_state
    svc_up = post.get("service_up")
    err_rate = post.get("error_rate")
    inv_state = post.get("invariants_state")
    inv_passed = True if inv_state == "PASSED" else (False if inv_state == "FAILED" else None)

    if sim.exec_status in ("SIMULATED_FAILED", "SIMULATED_TIMEOUT"):
        return VerificationResult(
            status=VerificationStatus.VERIFIED_FAILURE,
            observation_kind="SIMULATED_VERIFICATION",
            health_check_passed=False,
            metrics_stable=False,
            invariants_passed=inv_passed,
            details={"scenario": sim.scenario, "exec_status": sim.exec_status},
            summary=f"Simulated execution ended in {sim.exec_status}; recovery NOT verified.",
        )

    if svc_up is None or err_rate is None:
        return VerificationResult(
            status=VerificationStatus.INCONCLUSIVE,
            observation_kind="SIMULATED_VERIFICATION",
            health_check_passed=None,
            metrics_stable=None,
            invariants_passed=inv_passed,
            details={"scenario": sim.scenario},
            summary="Simulated telemetry inconclusive; manual review required.",
        )

    health_ok = svc_up == 1
    metrics_ok = float(err_rate) <= 0.02

    if health_ok and metrics_ok:
        return VerificationResult(
            status=VerificationStatus.VERIFIED_SUCCESS,
            observation_kind="SIMULATED_VERIFICATION",
            health_check_passed=True,
            metrics_stable=True,
            invariants_passed=inv_passed,  # Stays None if invariants are INSUFFICIENT_EVIDENCE
            details={"scenario": sim.scenario, "simulated_error_rate": err_rate, "invariants_state": inv_state},
            summary="Simulated health & metrics recovered (SIMULATED_VERIFICATION only; behavioral invariants still unverified without RO DB access).",
        )
    if health_ok and not metrics_ok:
        return VerificationResult(
            status=VerificationStatus.PARTIAL_RECOVERY,
            observation_kind="SIMULATED_VERIFICATION",
            health_check_passed=True,
            metrics_stable=False,
            invariants_passed=inv_passed,
            details={"scenario": sim.scenario, "simulated_error_rate": err_rate},
            summary="Service UP in simulation but error rate remains elevated (PARTIAL_RECOVERY).",
        )
    return VerificationResult(
        status=VerificationStatus.VERIFIED_FAILURE,
        observation_kind="SIMULATED_VERIFICATION",
        health_check_passed=False,
        metrics_stable=False,
        invariants_passed=inv_passed,
        details={"scenario": sim.scenario, "simulated_error_rate": err_rate},
        summary="Simulated recovery failed to restore service availability.",
    )
