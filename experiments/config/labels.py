from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ScenarioGroundTruth:
    """Ground-truth label stored strictly outside the prediction pipeline.

    MUST ONLY be imported by `experiments.evaluation.ground_truth_evaluator`
    (post-hoc scoring) and NEVER by telemetry adapters, detectors, RCA,
    active diagnostics, invariant evaluation, or remediation recommendation.
    """

    scenario_id: str
    ground_truth_fault: str
    ground_truth_service: str
    is_baseline_known_defect: bool = False
    label_notes: str = ""


GROUND_TRUTH_LABELS: Mapping[str, ScenarioGroundTruth] = {
    "F01": ScenarioGroundTruth(
        scenario_id="F01",
        ground_truth_fault="NORMAL_BASELINE",
        ground_truth_service="catalog-service",
        label_notes="Healthy steady-state read-only workload control (no injected fault).",
    ),
    "F02": ScenarioGroundTruth(
        scenario_id="F02",
        ground_truth_fault="CPU_SATURATION",
        ground_truth_service="catalog-service",
        label_notes="Elevated process_cpu_usage with healthy HTTP errors and DB pool.",
    ),
    "F03": ScenarioGroundTruth(
        scenario_id="F03",
        ground_truth_fault="MEMORY_PRESSURE",
        ground_truth_service="booking-service",
        label_notes="Elevated JVM heap utilization approaching pressure threshold.",
    ),
    "F04": ScenarioGroundTruth(
        scenario_id="F04",
        ground_truth_fault="SERVICE_UNAVAILABLE",
        ground_truth_service="booking-service",
        label_notes="Simulated outage: service_up=0 and connection-refused dependency logs.",
    ),
    "F05": ScenarioGroundTruth(
        scenario_id="F05",
        ground_truth_fault="DOWNSTREAM_LATENCY",
        ground_truth_service="catalog-service",
        label_notes="Elevated http_latency_p95 and multi-service slow downstream trace span.",
    ),
    "F06": ScenarioGroundTruth(
        scenario_id="F06",
        ground_truth_fault="DB_POOL_EXHAUSTION",
        ground_truth_service="booking-service",
        label_notes="HikariCP active/max saturation plus HikariPool timeout log signature.",
    ),
    "F07": ScenarioGroundTruth(
        scenario_id="F07",
        ground_truth_fault="SLOW_DATABASE",
        ground_truth_service="mysql-db",
        label_notes="Slow SQL JDBC trace span (>=250ms) and DB latency evidence.",
    ),
    "F08": ScenarioGroundTruth(
        scenario_id="F08",
        ground_truth_fault="DEPENDENCY_FAILURE",
        ground_truth_service="catalog-service",
        label_notes="Error trace spans and RestClientException/503 downstream failure logs.",
    ),
    "F09": ScenarioGroundTruth(
        scenario_id="F09",
        ground_truth_fault="APP_EXCEPTION",
        ground_truth_service="payment-service",
        label_notes="HTTP 5xx error-ratio spike with unhandled exception log signature.",
    ),
    "F10": ScenarioGroundTruth(
        scenario_id="F10",
        ground_truth_fault="AUTHORIZATION_POLICY_BYPASS",
        ground_truth_service="api-gateway",
        label_notes="HTTP 200 and normal infra masking INV-06 internal-route isolation failure.",
    ),
    "F11": ScenarioGroundTruth(
        scenario_id="F11",
        ground_truth_fault="DATA_CONSISTENCY_VIOLATION",
        ground_truth_service="booking-service",
        label_notes="HTTP 200 and normal infra masking INV-01 missing booking record.",
    ),
    "F12": ScenarioGroundTruth(
        scenario_id="F12",
        ground_truth_fault="DB_POOL_EXHAUSTION",
        ground_truth_service="catalog-service",
        label_notes=(
            "Ambiguous multi-cause incident where initial telemetry ties candidates; "
            "assigned DB_POOL_EXHAUSTION post-hoc so active probe outcome can be evaluated "
            "honestly (may be missed or misranked without empirical likelihoods!)."
        ),
    ),
}


def get_ground_truth_for_evaluation_only(scenario_id: str) -> ScenarioGroundTruth:
    if scenario_id not in GROUND_TRUTH_LABELS:
        raise KeyError(f"No ground-truth label registered for scenario '{scenario_id}'.")
    return GROUND_TRUTH_LABELS[scenario_id]
