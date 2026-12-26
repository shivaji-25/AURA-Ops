from __future__ import annotations

from experiments.config.schema import ExperimentScenario, ResourceLimits, ScenarioClassification

# All 12 Phase 11 controlled experiment scenarios.
# Classification strictly honors the 15.69 GB RAM host (0.09 GB free during discovery):
# NO second Docker stack, NO destructive container kills, NO real DB corruption.
SCENARIOS: tuple[ExperimentScenario, ...] = (
    ExperimentScenario(
        scenario_id="F01",
        name="Normal Application Workload Control",
        description="Bounded read-only HTTP GET baseline against live MyCineBook catalog & gateway.",
        target_service="catalog-service",
        ground_truth_fault="NORMAL_BASELINE",
        classification=ScenarioClassification.LIVE_ISOLATED,
        expected_observation="Establish healthy steady-state telemetry baseline with zero false positives.",
        preconditions=("15/15 containers Up", "8/8 Prometheus targets UP"),
        cleanup_procedure="Read-only workload; zero mutations to clean up.",
        abort_conditions=("HTTP 5xx rate > 20%", "Prometheus unreachable"),
        limits=ResourceLimits(max_duration_sec=30, max_requests=10),
    ),
    ExperimentScenario(
        scenario_id="F02",
        name="Bounded CPU Pressure",
        description="Controlled synthetic CPU saturation time-series fed through Phase 5 detectors.",
        target_service="catalog-service",
        ground_truth_fault="CPU_SATURATION",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Increased CPU utilization detected by threshold & Z-score detectors.",
        preconditions=("Isolated fixture mode", "No host CPU stress loop"),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Any host stress process spawned",),
    ),
    ExperimentScenario(
        scenario_id="F03",
        name="Bounded Memory Pressure",
        description="Controlled JVM heap pressure time-series evaluated without risking host OOM.",
        target_service="booking-service",
        ground_truth_fault="MEMORY_PRESSURE",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Increased memory utilization and anomaly flagging.",
        preconditions=("Isolated fixture mode", "Free RAM < 2 GB on host"),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Host free RAM < 64 MB",),
    ),
    ExperimentScenario(
        scenario_id="F04",
        name="Temporary Service Unavailability",
        description="Simulated unavailability & dependency failure evaluated across RCA + SIMULATE_SERVICE_RESTART.",
        target_service="booking-service",
        ground_truth_fault="SERVICE_UNAVAILABLE",
        classification=ScenarioClassification.SIMULATED,
        expected_observation="Health and dependency failure triggers safe restart simulation proposal.",
        preconditions=("SIMULATION_ONLY mode", "No real container stopped"),
        cleanup_procedure="Verify real booking-service remains UP.",
        abort_conditions=("Real container state mutated",),
    ),
    ExperimentScenario(
        scenario_id="F05",
        name="Increased API Latency",
        description="Controlled elevated p95 latency series evaluated against rolling Z-score baseline.",
        target_service="catalog-service",
        ground_truth_fault="DOWNSTREAM_LATENCY",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Elevated response-time Z-score anomaly detected.",
        preconditions=("Isolated fixture mode",),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Timeout exceeded",),
    ),
    ExperimentScenario(
        scenario_id="F06",
        name="Database Connection Pool Pressure",
        description="Controlled HikariCP active/max utilization spike evaluated via Phase 5/6.",
        target_service="booking-service",
        ground_truth_fault="DB_POOL_EXHAUSTION",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Connection-pool saturation flagged cleanly.",
        preconditions=("Isolated fixture mode", "Zero real DB saturation"),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Real MySQL touched",),
    ),
    ExperimentScenario(
        scenario_id="F07",
        name="Slow Database Operations",
        description="Controlled slow-SQL latency profile mapped to advisory investigation.",
        target_service="mysql-db",
        ground_truth_fault="SLOW_DATABASE",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Database latency anomaly mapped to RECOMMEND_MANUAL_INVESTIGATION.",
        preconditions=("Isolated fixture mode",),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Real MySQL touched",),
    ),
    ExperimentScenario(
        scenario_id="F08",
        name="Downstream Dependency Delay",
        description="Controlled upstream/downstream delay fixture evaluated with cyclic graph awareness.",
        target_service="catalog-service",
        ground_truth_fault="DEPENDENCY_FAILURE",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Dependency delay surfaced in RCA candidates.",
        preconditions=("Isolated fixture mode",),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Timeout exceeded",),
    ),
    ExperimentScenario(
        scenario_id="F09",
        name="Controlled HTTP Error Spike",
        description="Controlled HTTP 5xx error-ratio spike evaluated via threshold & Z-score detectors.",
        target_service="payment-service",
        ground_truth_fault="APP_EXCEPTION",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Elevated error ratio triggers APP_EXCEPTION candidate.",
        preconditions=("Isolated fixture mode",),
        cleanup_procedure="Discard in-memory fixture series.",
        abort_conditions=("Timeout exceeded",),
    ),
    ExperimentScenario(
        scenario_id="F10",
        name="Incorrect HTTP 200 Response (Behavioral Violation)",
        description="HTTP 200 with NORMAL infra but inconsistent business state (INV-06 / INV-01 fixture).",
        target_service="api-gateway",
        ground_truth_fault="AUTHORIZATION_POLICY_BYPASS",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="Behavioral invariant violation flagged despite HTTP 200 & normal infra.",
        preconditions=("Isolated fixture mode", "Live INV-06 control recorded separately"),
        cleanup_procedure="Discard fixture observation.",
        abort_conditions=("Real gateway modified",),
    ),
    ExperimentScenario(
        scenario_id="F11",
        name="Missing Expected Booking Result",
        description="HTTP 200 + NORMAL infra + booking_record_exists=False evaluated against INV-01.",
        target_service="booking-service",
        ground_truth_fault="DATA_CONSISTENCY_VIOLATION",
        classification=ScenarioClassification.FIXTURE_BASED,
        expected_observation="BEHAVIORAL_ANOMALY raised and escalated to human operator.",
        preconditions=("Isolated fixture mode", "Zero cinebook_* writes"),
        cleanup_procedure="Discard fixture observation.",
        abort_conditions=("Real booking created",),
    ),
    ExperimentScenario(
        scenario_id="F12",
        name="Ambiguous Diagnostic Evidence (Active Observability)",
        description="Uniform/tied heuristic candidate distribution evaluated by Phase 7 IG/Cost probe selector.",
        target_service="catalog-service",
        ground_truth_fault="SERVICE_UNAVAILABLE",
        classification=ScenarioClassification.SIMULATED,
        expected_observation="Entropy reduced via cost-aware Utility(q)=IG(q)/Cost(q) probe selection.",
        preconditions=("EXPERT_PRIOR likelihoods labeled honestly",),
        cleanup_procedure="Pure in-memory belief update.",
        abort_conditions=("Beliefs fail normalization",),
    ),
)


class ScenarioRegistry:
    def __init__(self, items: tuple[ExperimentScenario, ...] = SCENARIOS) -> None:
        self._by_id: dict[str, ExperimentScenario] = {}
        for item in items:
            item.validate()
            if item.scenario_id in self._by_id:
                raise ValueError(f"Duplicate scenario_id '{item.scenario_id}'.")
            self._by_id[item.scenario_id] = item

    def get(self, scenario_id: str) -> ExperimentScenario:
        if scenario_id not in self._by_id:
            raise ValueError(f"Unknown or unapproved scenario_id '{scenario_id}'.")
        return self._by_id[scenario_id]

    def list_all(self) -> list[ExperimentScenario]:
        return list(self._by_id.values())
