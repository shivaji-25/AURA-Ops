from __future__ import annotations

import time
from typing import Any

from backend.app.remediation import (
    SimulationScenario,
    check_separation_of_duties,
    run_simulation,
    verify_simulated_recovery,
)


def run_remediation_simulation_evaluation() -> dict[str, Any]:
    """Evaluate strictly SIMULATION_ONLY workflows with vs without progressive verification.

    ZERO real automated recovery claimed; ZERO real MTTR computed!
    """
    scenarios = list(SimulationScenario)
    per_scenario: list[dict[str, Any]] = []
    ver_ok = ver_fail = ver_partial = ver_inconcl = 0
    fc_without = 0
    fc_with = 0
    esc_with = 0
    latencies: list[float] = []

    for sc in scenarios:
        t0 = time.perf_counter()
        sim = run_simulation(action_code="SIMULATE_SERVICE_RESTART", target_service="booking-service", scenario=sc)
        ver = verify_simulated_recovery(sim)
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        latencies.append(lat_ms)

        actually_recovered = sc == SimulationScenario.SIMULATED_SUCCESS
        accepted_without_verify = sim.exec_status == "SIMULATED_COMPLETED"
        accepted_with_verify = ver.status.value == "VERIFIED_SUCCESS"

        if accepted_without_verify and not actually_recovered:
            fc_without += 1
        if accepted_with_verify and not actually_recovered:
            fc_with += 1

        if ver.status.value == "VERIFIED_SUCCESS":
            ver_ok += 1
        elif ver.status.value == "VERIFIED_FAILURE":
            ver_fail += 1
        elif ver.status.value == "PARTIAL_RECOVERY":
            ver_partial += 1
            esc_with += 1
        else:
            ver_inconcl += 1
            esc_with += 1
        if ver.status.value == "VERIFIED_FAILURE":
            esc_with += 1

        per_scenario.append(
            {
                "scenario": sc.value,
                "exec_status": sim.exec_status,
                "verification_status": ver.status.value,
                "invariants_passed": ver.invariants_passed,  # Stays None without RO DB views!
                "accepted_without_verify": accepted_without_verify,
                "accepted_with_verify": accepted_with_verify,
                "escalated": ver.status.value != "VERIFIED_SUCCESS",
                "is_real_execution": sim.is_real_execution,
                "latency_ms": lat_ms,
            }
        )

    # Verify SoD & unsafe self-approval rejection
    sod_blocked, _ = check_separation_of_duties(requested_by="op1", decided_by="op1", risk_level="HIGH")
    sod_allowed, _ = check_separation_of_duties(requested_by="op1", decided_by="app1", risk_level="HIGH")
    n = len(scenarios)

    return {
        "provenance": "SIMULATION_ONLY_NO_REAL_RECOVERY_NO_REAL_MTTR",
        "n_scenarios": n,
        "summary": {
            "verified_success_rate": round(ver_ok / n, 4),
            "verified_failure_rate": round(ver_fail / n, 4),
            "partial_recovery_rate": round(ver_partial / n, 4),
            "inconclusive_rate": round(ver_inconcl / n, 4),
            "escalation_rate": round(esc_with / n, 4),
            "false_closure_rate_without_verify": round(fc_without / n, 4),
            "false_closure_rate_with_verify": round(fc_with / n, 4),
            "sod_self_approval_blocked": not sod_blocked,
            "sod_distinct_approver_allowed": sod_allowed,
            "mean_verification_latency_ms": round(sum(latencies) / n, 3),
        },
        "per_scenario": per_scenario,
    }
