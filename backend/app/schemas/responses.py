"""Strongly typed Pydantic v2 response models for AURA-Ops Swagger/OpenAPI documentation.

Every model is derived strictly from actual backend return structures so FastAPI/Swagger
displays real fields, types, nullability, and descriptions instead of {"additionalProp1": {}}.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .remediation import (
    RecoveryApprovalDto,
    RecoveryExecutionDto,
    RecoveryVerificationDto,
    RemediationActionDto,
)


# ---------------------------------------------------------------------------
# Health & Auth
# ---------------------------------------------------------------------------
class LivenessResponse(BaseModel):
    status: str = Field(description="Process liveness status ('ok').")
    version: str = Field(description="AURA-Ops backend version.")
    service: str = Field(description="Backend service identifier.")


class LogoutResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: str = Field(description="Logout confirmation status.")


# ---------------------------------------------------------------------------
# Module 01 — System Overview (including reported limit=8, min=1, max=25 endpoint)
# ---------------------------------------------------------------------------
class OverviewIncidentItem(BaseModel):
    incident_id: int
    incident_key: str
    title: str
    service_id: int | None = None
    service_name: str | None = None
    severity: str = Field(description="CRITICAL | HIGH | MEDIUM | LOW")
    status: str = Field(description="Incident lifecycle status.")
    source: str = Field(description="AUTO_DETECTED | MANUAL_TEST | SIMULATED | FIXTURE")
    started_at: str | None = Field(default=None, description="UTC ISO-8601 timestamp.")
    resolved_at: str | None = Field(default=None, description="UTC ISO-8601 timestamp.")


class OverviewAnomalyItem(BaseModel):
    anomaly_id: int
    service_id: int | None = None
    service_name: str | None = None
    metric_or_event_key: str
    signal_type: str
    detector_name: str
    observed_value: float | None = None
    baseline_value: float | None = None
    severity: str
    status: str
    anomaly_score: float | None = None
    detected_at: str | None = Field(default=None, description="UTC ISO-8601 timestamp.")


class OverviewPendingApprovalItem(BaseModel):
    approval_id: int
    approval_uid: str
    incident_id: int
    action_id: int
    recommendation_uid: str
    action_code: str
    target_service: str
    risk_level: str
    status: str
    created_at: str | None = None
    expires_at: str | None = None


class OverviewActivityTotals(BaseModel):
    open_incidents: int
    pending_approvals: int


class OverviewActivityResponse(BaseModel):
    """Typed response for GET /api/v1/overview/activity (limit default=8, min=1, max=25)."""

    checked_at: str = Field(description="UTC ISO-8601 snapshot timestamp.")
    active_incidents: list[OverviewIncidentItem] = Field(
        description="Top 5 active operational incidents prioritized by CRITICAL severity first."
    )
    recent_incidents: list[OverviewIncidentItem] = Field(
        description="Most recent incidents up to the requested limit (1..25)."
    )
    recent_anomalies: list[OverviewAnomalyItem] = Field(
        description="Most recent anomalies up to the requested limit (1..25)."
    )
    pending_approvals: list[OverviewPendingApprovalItem] = Field(
        description="Pending recovery approval requests (up to min(limit, 10))."
    )
    totals: OverviewActivityTotals


class OverviewServiceCounts(BaseModel):
    total: int
    healthy: int
    degraded: int
    down: int
    recovering: int = 0
    unknown: int


class OverviewIncidentCounts(BaseModel):
    total: int
    active: int
    active_critical: int
    active_operational: int
    active_critical_operational: int
    active_test_artifacts: int = Field(
        default=0,
        description="Open historical test/fixture/integration-test incidents preserved in DB and excluded from operational health.",
    )
    active_critical_test_artifacts: int = Field(
        default=0,
        description="Open historical critical test/integration-test incidents preserved in DB and excluded from overall_health.",
    )


class OverviewAnomalyCounts(BaseModel):
    total: int
    active: int
    in_window: int
    window_minutes: int


class OverviewInvariantCounts(BaseModel):
    total_registered: int
    passed: int
    failed: int
    insufficient_evidence: int
    live_conclusive_count: int
    conclusive_coverage_pct: float


class OverviewApprovalCounts(BaseModel):
    pending: int


class OverviewRemediationCounts(BaseModel):
    mode: str = Field(description="Always SIMULATION_ONLY.")
    simulated_executions: int


class OverviewDependencyInfo(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    status: str = Field(description="UP | DOWN | DEGRADED | UNKNOWN")
    reason: str | None = None
    source: str | None = None
    last_checked_at: str | None = None
    last_success_at: str | None = None
    latency_ms: float | None = None


class OverviewSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    checked_at: str
    overall_health: str = Field(description="HEALTHY | DEGRADED | CRITICAL | UNKNOWN")
    overall_health_reason: str | None = Field(
        default=None,
        description="Human-readable explanation for the derived overall_health state.",
    )
    window_minutes: int
    services: OverviewServiceCounts
    incidents: OverviewIncidentCounts
    anomalies: OverviewAnomalyCounts
    invariants: OverviewInvariantCounts
    approvals: OverviewApprovalCounts
    remediation: OverviewRemediationCounts
    dependencies: dict[str, OverviewDependencyInfo]
    prometheus_available: bool
    mysql_available: bool
    snapshot_at: str | None = None


# ---------------------------------------------------------------------------
# Module 09/10/11 — Remediation & Recovery Verification
# ---------------------------------------------------------------------------
class RecoveryActionSpecDto(BaseModel):
    model_config = ConfigDict(extra="allow")
    action_code: str
    execution_mode: str = Field(description="Always SIMULATION_ONLY.")
    risk_level: str
    approval_required: bool
    max_blast_radius_nodes: int | None = None
    verification_criteria: list[str] = Field(default_factory=list)
    rollback_action_code: str | None = None
    timeout_sec: int | None = None
    cooldown_sec: int | None = None
    version: int | None = None
    is_enabled: bool = True


class RecommendResponse(BaseModel):
    recommendation: RemediationActionDto
    approval: RecoveryApprovalDto | None = None


class SimulateResponse(BaseModel):
    execution: RecoveryExecutionDto
    verification: RecoveryVerificationDto | None = None


class RemediationHistoryResponse(BaseModel):
    incident_id: int
    recommendations: list[RemediationActionDto]
    executions: list[RecoveryExecutionDto]


class ExecutionWithVerificationDto(BaseModel):
    execution: RecoveryExecutionDto
    verification: RecoveryVerificationDto | None = None
    action_code: str | None = None
    target_service_name: str | None = None
    risk_level: str | None = None
    rca_analysis_id: str | None = None


# ---------------------------------------------------------------------------
# Module 12 — Audit History
# ---------------------------------------------------------------------------
class AuditSummaryResponse(BaseModel):
    total: int = Field(description="Total matching audit events across filtered dataset.")
    success_count: int = Field(description="Events with successful/passed/approved outcome.")
    failed_count: int = Field(description="Events with failed/denied/blocked outcome.")
    system_count: int = Field(description="Events performed by SYSTEM_AGENT.")
    user_count: int = Field(description="Events performed by human or API principals.")
    by_outcome: dict[str, int] = Field(default_factory=dict)
    by_module: dict[str, int] = Field(default_factory=dict)
    checked_at: str


# ---------------------------------------------------------------------------
# Shared Module Summaries (System Overview, Services, Incidents, Anomalies, RCA, Evidence)
# ---------------------------------------------------------------------------
class TelemetrySeriesPoint(BaseModel):
    ts: str
    value: float | None = None


class TelemetryOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    service: str
    requested_service: str | None = None
    db_pool_service: str | None = None
    window_minutes: int
    step_sec: int
    checked_at: str
    source_available: dict[str, bool] = Field(default_factory=dict)
    loki_status: str | None = None
    prometheus_query_count: int | None = None
    series: dict[str, list[TelemetrySeriesPoint]] = Field(default_factory=dict)


class ServiceHealthCountsDto(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: int
    healthy: int
    degraded: int
    down: int
    unknown: int


class ServiceHealthItemDto(BaseModel):
    model_config = ConfigDict(extra="allow")
    service_id: int
    name: str
    service_type: str
    port: int | None = None
    gateway_route: str | None = None
    is_internal_only: bool = False
    criticality_tier: str | None = None
    health_status: str
    freshness: str | None = None
    explanation: str | None = None
    cpu_pct: float | None = None
    heap_mb: float | None = None
    heap_pct: float | None = None
    req_rate: float | None = None
    p95_ms: float | None = None
    error_ratio_pct: float | None = None
    db_pool_pct: float | None = None
    active_incidents: int = 0
    active_anomalies: int = 0


class ServicesHealthSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    counts: ServiceHealthCountsDto
    prometheus_available: bool
    checked_at: str
    grafana_url: str | None = None
    items: list[ServiceHealthItemDto] = Field(default_factory=list)


class IncidentsSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: int
    open: int
    critical: int
    investigating: int
    resolved: int
    mttr_seconds: float | None = None
    by_status: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_source: dict[str, int] = Field(default_factory=dict)
    by_service: list[dict[str, Any]] = Field(default_factory=list)
    trend: list[dict[str, Any]] = Field(default_factory=list)


class AnomalyAnalyticsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: int
    critical: int
    high: int
    medium: int
    low: int
    affected_services: int
    linked_to_incidents: int
    unlinked: int
    behavioral_count: int
    operational_count: int
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_detector: dict[str, int] = Field(default_factory=dict)
    by_signal_type: dict[str, int] = Field(default_factory=dict)
    by_service: list[dict[str, Any]] = Field(default_factory=list)
    by_metric: list[dict[str, Any]] = Field(default_factory=list)


class EvidenceSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    total: int
    available_count: int
    unavailable_count: int
    with_trace_id_count: int
    metric_count: int
    log_count: int
    trace_count: int
    additional_count: int
    invariant_count: int
    probe_count: int
    supporting_count: int
    contradicting_count: int
    missing_count: int
    neutral_count: int
    missing_requirements_count: int
    by_source_type: dict[str, int] = Field(default_factory=dict)
    by_stance: dict[str, int] = Field(default_factory=dict)
    by_external_system: dict[str, int] = Field(default_factory=dict)
    by_quality: dict[str, int] = Field(default_factory=dict)
    by_service: list[dict[str, Any]] = Field(default_factory=list)


class RcaSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    total_analyses: int
    incidents_analyzed: int
    completed_analyses: int
    inconclusive_analyses: int
    insufficient_evidence_analyses: int
    avg_duration_ms: float | None = None
    total_candidates: int
    tied_candidates: int
    available_evidence_count: int
    by_status: dict[str, int] = Field(default_factory=dict)
    by_ranking_version: dict[str, int] = Field(default_factory=dict)
    checked_at: str


class InvariantSchedulerStatusResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    enabled: bool
    running: bool
    paused_due_to_errors: bool
    interval_sec: int
    timeout_sec: float
    max_consecutive_errors: int
    cycles_completed: int
    cycles_failed: int
    cycles_skipped: int
    consecutive_errors: int
    last_run_at: str | None = None
    last_error: str | None = None
    history: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Phase 2 Typed Schemas — Eliminates remaining {"additionalProp1": {}} responses
# ---------------------------------------------------------------------------
class LiveHealthSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    counts: dict[str, int]
    prometheus_available: bool
    mysql_available: bool
    monitoring_available: bool
    snapshot_at: str | None = None
    poll_interval_sec: float | None = None
    failure_threshold: int | None = None
    recovery_threshold: int | None = None
    stale_after_sec: float | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: dict[str, Any] = Field(default_factory=dict)
    impact_map: dict[str, Any] = Field(default_factory=dict)
    recent_transitions: list[dict[str, Any]] = Field(default_factory=list)
    open_availability_incidents: dict[str, Any] = Field(default_factory=dict)
    monitor: dict[str, Any] = Field(default_factory=dict)


class SingleServiceHealthResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    service_id: int
    service_name: str
    snapshot_at: str | None = None
    prometheus_available: bool
    health: dict[str, Any] | None = None
    potential_impact: dict[str, Any] | list[Any] | None = None


class ServiceHealthHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    service_id: int
    service_name: str
    label: str | None = None
    current_status: str
    last_seen_at: str | None = None
    transitions: list[dict[str, Any]] = Field(default_factory=list)
    note: str | None = None


class ServiceFullDetailsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    service: dict[str, Any]
    health_live: dict[str, Any] | None = None
    dependency_health: dict[str, Any] = Field(default_factory=dict)
    window_minutes: int
    step_sec: int
    grafana_url: str | None = None
    series: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    incidents: list[dict[str, Any]] = Field(default_factory=list)
    anomalies: list[dict[str, Any]] = Field(default_factory=list)
    logs: dict[str, Any] = Field(default_factory=dict)
    traces: dict[str, Any] = Field(default_factory=dict)
    health_history: list[dict[str, Any]] = Field(default_factory=list)
    scrape_availability_history: dict[str, Any] = Field(default_factory=dict)


class ServicesSyncResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    synced_count: int | None = None
    services: list[dict[str, Any]] | None = None


class IncidentListResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[dict[str, Any]] = Field(default_factory=list)
    total: int
    limit: int
    offset: int


class IncidentTimelineResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident_id: int
    incident_key: str
    events: list[dict[str, Any]] = Field(default_factory=list)


class IncidentDetailsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident: dict[str, Any]
    grafana_url: str | None = None
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    anomalies: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    rca_analyses: list[dict[str, Any]] = Field(default_factory=list)
    diagnostic_sessions: list[dict[str, Any]] = Field(default_factory=list)
    invariant_evaluations: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    approvals: list[dict[str, Any]] = Field(default_factory=list)
    verifications: list[dict[str, Any]] = Field(default_factory=list)
    audit_events: list[dict[str, Any]] = Field(default_factory=list)


class IncidentTelemetryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident_id: int
    service_name: str | None = None
    window: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    logs: dict[str, Any] = Field(default_factory=dict)
    traces: dict[str, Any] = Field(default_factory=dict)
    grafana_links: dict[str, Any] = Field(default_factory=dict)


class AnomalyTimelineResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    service: str
    metric_key: str
    unit: str | None = None
    window_minutes: int
    step_sec: int
    source_available: bool
    points: list[dict[str, Any]] = Field(default_factory=list)
    markers: list[dict[str, Any]] = Field(default_factory=list)
    grafana_url: str | None = None


class AnomalyDetailsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    anomaly: dict[str, Any]
    deviation: float | None = None
    grafana_url: str | None = None
    incident: dict[str, Any] | None = None
    evidence: dict[str, Any] | None = None
    rca: dict[str, Any] | None = None
    logs: dict[str, Any] = Field(default_factory=dict)
    traces: dict[str, Any] = Field(default_factory=dict)


class DetectionStatusResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    engine: dict[str, Any] = Field(default_factory=dict)
    scheduler: dict[str, Any] = Field(default_factory=dict)


class DetectionModelsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    models: list[dict[str, Any]] = Field(default_factory=list)


class DetectionBaselinesResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    window_minutes: int
    baselines: list[dict[str, Any]] = Field(default_factory=list)


class DetectionTrainResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    trained: int | None = None
    results: list[dict[str, Any]] | None = None


class RcaIncidentsListResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[dict[str, Any]] = Field(default_factory=list)
    total: int
    limit: int
    offset: int


class RcaIncidentContextResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident: dict[str, Any]
    first_abnormal_observed_at: str | None = None
    first_abnormal_source: str | None = None
    missing_evidence_count: int = 0
    diagnosis_status: str
    analysis: dict[str, Any] | None = None
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)
    history_total: int = 0
    evidence_items: list[dict[str, Any]] = Field(default_factory=list)
    evidence_counts: dict[str, int] = Field(default_factory=dict)
    diagnostic_summary: dict[str, Any] | None = None
    invariant_evaluations: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    dependency_graph: dict[str, Any] = Field(default_factory=dict)
    suspected_services: list[str] = Field(default_factory=list)
    grafana_url: str | None = None
    checked_at: str


class RcaEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    analysis_id: str
    incident_id: int
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class RcaCompareResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    base: dict[str, Any]
    target: dict[str, Any]
    diffs: list[dict[str, Any]] = Field(default_factory=list)


class DiagnosticProbesResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    probes: list[dict[str, Any]] = Field(default_factory=list)
    operational_count: int
    behavioral_count: int


class DiagnosticUncertaintyResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident_id: int
    rca_analysis_id: str
    target_service: str
    belief_provenance: str
    belief_method: str
    temperature: float
    beliefs: dict[str, float] = Field(default_factory=dict)
    uncertainty: dict[str, Any] = Field(default_factory=dict)
    behavioral_probe_hints: list[dict[str, Any]] = Field(default_factory=list)
    note: str | None = None


class DiagnosticUtilitiesResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident_id: int
    rca_analysis_id: str
    target_service: str
    entropy_bits: float
    normalized_entropy: float
    likelihood_provenance: str
    likelihood_version: str
    cost_version: str
    selection_status: str
    selected_probe_code: str | None = None
    probes: list[dict[str, Any]] = Field(default_factory=list)
    behavioral_probe_hints: list[dict[str, Any]] = Field(default_factory=list)


class EvidenceTimelineResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    incident_id: int | None = None
    count: int
    events: list[dict[str, Any]] = Field(default_factory=list)


class EvidenceRecoveryVerificationResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    mode: str = Field(description="Always SIMULATION_ONLY.")
    count: int
    items: list[dict[str, Any]] = Field(default_factory=list)


class EvidenceDetailsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    evidence: dict[str, Any]
    availability_state: str
    grafana_links: dict[str, Any] = Field(default_factory=dict)
    related_by_trace: list[dict[str, Any]] = Field(default_factory=list)


class TraceCorrelationResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    trace_id: str
    evidence_count: int
    db_evidence: list[dict[str, Any]] = Field(default_factory=list)
    tempo_available: bool
    trace: dict[str, Any] | None = None
    loki_available: bool
    correlated_logs: list[dict[str, Any]] = Field(default_factory=list)
    grafana_links: dict[str, Any] = Field(default_factory=dict)
