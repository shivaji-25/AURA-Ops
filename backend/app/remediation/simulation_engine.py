from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from enum import StrEnum


class SimulationScenario(StrEnum):
    SIMULATED_SUCCESS = "SIMULATED_SUCCESS"
    SIMULATED_FAILURE = "SIMULATED_FAILURE"
    SIMULATED_TIMEOUT = "SIMULATED_TIMEOUT"
    SIMULATED_PARTIAL_RECOVERY = "SIMULATED_PARTIAL_RECOVERY"
    SIMULATED_NO_IMPROVEMENT = "SIMULATED_NO_IMPROVEMENT"
    SIMULATED_INCONCLUSIVE = "SIMULATED_INCONCLUSIVE"


@dataclass(frozen=True)
class SimulatedExecutionResult:
    execution_uid: str
    action_code: str
    target_service: str
    scenario: str
    exec_status: str  # "SIMULATED_COMPLETED" | "SIMULATED_FAILED" | "SIMULATED_TIMEOUT"
    duration_ms: float
    is_real_execution: bool  # Always False in Phase 9!
    resolves_real_incident: bool  # Always False in Phase 9!
    simulated_post_state: dict[str, object]
    summary: str


def run_simulation(
    *,
    action_code: str,
    target_service: str,
    scenario: SimulationScenario = SimulationScenario.SIMULATED_SUCCESS,
    timeout_sec: int = 30,
) -> SimulatedExecutionResult:
    """Strictly isolated SIMULATION_ONLY executor.

    NEVER touches Docker, MyCineBook containers, databases, configs, or Prometheus/Loki/Tempo.
    """
    t0 = time.perf_counter()
    uid = f"SIM-{uuid.uuid4().hex[:12].upper()}"
    _ = timeout_sec

    if scenario == SimulationScenario.SIMULATED_SUCCESS:
        status = "SIMULATED_COMPLETED"
        post = {"service_up": 1, "error_rate": 0.0, "latency_p95_ms": 120, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' on '{target_service}' completed cleanly. Real incident NOT auto-resolved."
    elif scenario == SimulationScenario.SIMULATED_PARTIAL_RECOVERY:
        status = "SIMULATED_COMPLETED"
        post = {"service_up": 1, "error_rate": 0.08, "latency_p95_ms": 650, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' on '{target_service}' achieved partial recovery only."
    elif scenario == SimulationScenario.SIMULATED_NO_IMPROVEMENT:
        status = "SIMULATED_COMPLETED"
        post = {"service_up": 0, "error_rate": 0.45, "latency_p95_ms": 2200, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' produced no improvement in simulated state."
    elif scenario == SimulationScenario.SIMULATED_TIMEOUT:
        status = "SIMULATED_TIMEOUT"
        post = {"service_up": None, "error_rate": None, "latency_p95_ms": None, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' timed out during simulation."
    elif scenario == SimulationScenario.SIMULATED_INCONCLUSIVE:
        status = "SIMULATED_COMPLETED"
        post = {"service_up": None, "error_rate": None, "latency_p95_ms": None, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' yielded inconclusive simulated observations."
    else:
        status = "SIMULATED_FAILED"
        post = {"service_up": 0, "error_rate": 0.55, "latency_p95_ms": 3000, "invariants_state": "INSUFFICIENT_EVIDENCE"}
        msg = f"[SIMULATION_ONLY] '{action_code}' failed during simulation."

    return SimulatedExecutionResult(
        execution_uid=uid,
        action_code=action_code,
        target_service=target_service,
        scenario=scenario.value,
        exec_status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        is_real_execution=False,
        resolves_real_incident=False,
        simulated_post_state=post,
        summary=msg,
    )
