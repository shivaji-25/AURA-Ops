from __future__ import annotations

from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from ..adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from ..core.config import Settings, get_settings
from ..core.security import Role, require_roles
from ..database import get_db
from ..detection import DetectionEngine, IsolationForestDetector, RollingZScoreDetector, StaticThresholdDetector
from ..rca import ServiceDependencyGraph
from ..invariants import BusinessEvidenceCollector
from ..services import (
    AnomalyService,
    AuditService,
    DetectionScheduler,
    DiagnosticsService,
    DisabledEmailTransport,
    EvidenceService,
    HealthMonitorConfig,
    IncidentService,
    IncidentWorkflowService,
    InvariantScheduler,
    InvariantService,
    LocalTestEmailTransport,
    NotificationService,
    RcaService,
    RealtimeHealthMonitor,
    RemediationService,
    ServiceRegistryService,
    TelemetryService,
)


@lru_cache(maxsize=8)
def _cached_prometheus_adapter(url: str, timeout_sec: float, max_retries: int) -> PrometheusAdapter:
    return PrometheusAdapter(url, timeout_sec=timeout_sec, max_retries=max_retries)


@lru_cache(maxsize=8)
def _cached_loki_adapter(url: str, timeout_sec: float, max_retries: int, max_limit: int) -> LokiAdapter:
    return LokiAdapter(url, timeout_sec=timeout_sec, max_retries=max_retries, max_limit=max_limit)


@lru_cache(maxsize=8)
def _cached_tempo_adapter(url: str, timeout_sec: float, max_retries: int, max_limit: int) -> TempoAdapter:
    return TempoAdapter(url, timeout_sec=timeout_sec, max_retries=max_retries, max_limit=max_limit)


def get_prometheus_adapter(cfg: Settings = Depends(get_settings)) -> PrometheusAdapter:
    return _cached_prometheus_adapter(
        cfg.prometheus_url,
        cfg.telemetry_timeout_sec,
        cfg.telemetry_max_retries,
    )


def get_loki_adapter(cfg: Settings = Depends(get_settings)) -> LokiAdapter:
    return _cached_loki_adapter(
        cfg.loki_url,
        cfg.telemetry_timeout_sec,
        cfg.telemetry_max_retries,
        cfg.telemetry_max_log_limit,
    )


def get_tempo_adapter(cfg: Settings = Depends(get_settings)) -> TempoAdapter:
    return _cached_tempo_adapter(
        cfg.tempo_url,
        cfg.telemetry_timeout_sec,
        cfg.telemetry_max_retries,
        cfg.telemetry_max_trace_limit,
    )


@lru_cache(maxsize=1)
def get_detection_engine() -> DetectionEngine:
    cfg = get_settings()
    return DetectionEngine(
        threshold_detector=StaticThresholdDetector(),
        zscore_detector=RollingZScoreDetector(
            z_threshold=cfg.detection_z_threshold,
            window_minutes=cfg.detection_baseline_window_minutes,
            min_samples=cfg.detection_min_baseline_samples,
        ),
        iforest_detector=IsolationForestDetector(
            min_training_samples=cfg.detection_iforest_min_samples,
            contamination=cfg.detection_iforest_contamination,
            random_state=cfg.detection_iforest_random_state,
        ),
        min_agreeing_detectors=cfg.detection_min_agreeing_detectors,
    )


_scheduler_singleton: DetectionScheduler | None = None


def set_detection_scheduler(scheduler: DetectionScheduler) -> None:
    global _scheduler_singleton
    _scheduler_singleton = scheduler


def get_detection_scheduler() -> DetectionScheduler:
    global _scheduler_singleton
    if _scheduler_singleton is None:
        cfg = get_settings()
        _scheduler_singleton = DetectionScheduler(interval_sec=cfg.detection_interval_sec, cycle_fn=lambda: {})
    return _scheduler_singleton


def get_telemetry_service(
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
    loki: LokiAdapter = Depends(get_loki_adapter),
    tempo: TempoAdapter = Depends(get_tempo_adapter),
) -> TelemetryService:
    return TelemetryService(prometheus=prometheus, loki=loki, tempo=tempo)


def get_service_registry(
    db: Session = Depends(get_db),
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
) -> ServiceRegistryService:
    return ServiceRegistryService(db, prometheus=prometheus)


def get_evidence_service(db: Session = Depends(get_db)) -> EvidenceService:
    return EvidenceService(db)


def get_incident_service(db: Session = Depends(get_db)) -> IncidentService:
    return IncidentService(db)


def get_audit_service(db: Session = Depends(get_db)) -> AuditService:
    return AuditService(db)


def get_anomaly_service(
    db: Session = Depends(get_db),
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
    engine: DetectionEngine = Depends(get_detection_engine),
    cfg: Settings = Depends(get_settings),
) -> AnomalyService:
    return AnomalyService(db, prometheus=prometheus, engine=engine, cooldown_sec=cfg.detection_cooldown_sec)


@lru_cache(maxsize=1)
def get_dependency_graph() -> ServiceDependencyGraph:
    return ServiceDependencyGraph()


def get_rca_service(
    db: Session = Depends(get_db),
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
    loki: LokiAdapter = Depends(get_loki_adapter),
    tempo: TempoAdapter = Depends(get_tempo_adapter),
    graph: ServiceDependencyGraph = Depends(get_dependency_graph),
) -> RcaService:
    return RcaService(db, prometheus=prometheus, loki=loki, tempo=tempo, graph=graph)


_invariant_scheduler_singleton: InvariantScheduler | None = None


def set_invariant_scheduler(scheduler: InvariantScheduler) -> None:
    global _invariant_scheduler_singleton
    _invariant_scheduler_singleton = scheduler


def get_invariant_scheduler() -> InvariantScheduler:
    global _invariant_scheduler_singleton
    if _invariant_scheduler_singleton is None:
        cfg = get_settings()
        _invariant_scheduler_singleton = InvariantScheduler(
            interval_sec=cfg.invariant_scheduler_interval_sec,
            enabled=cfg.invariant_scheduler_enabled,
            timeout_sec=cfg.invariant_scheduler_timeout_sec,
            cycle_fn=lambda: {},
        )
    return _invariant_scheduler_singleton


_health_monitor_singleton: RealtimeHealthMonitor | None = None


def set_health_monitor(monitor: RealtimeHealthMonitor) -> None:
    global _health_monitor_singleton
    _health_monitor_singleton = monitor


def get_health_monitor() -> RealtimeHealthMonitor:
    global _health_monitor_singleton
    if _health_monitor_singleton is None:
        from ..database import get_session_factory, ping_database

        cfg = get_settings()
        prom = PrometheusAdapter(
            cfg.prometheus_url,
            timeout_sec=cfg.health_check_timeout_seconds,
            max_retries=0,
        )
        _health_monitor_singleton = RealtimeHealthMonitor(
            config=HealthMonitorConfig(
                enabled=cfg.health_monitor_enabled,
                interval_sec=cfg.health_check_interval_seconds,
                timeout_sec=cfg.health_check_timeout_seconds,
                failure_threshold=cfg.health_failure_threshold,
                recovery_threshold=cfg.health_recovery_threshold,
                max_concurrency=cfg.health_max_concurrency,
                stale_after_sec=cfg.health_stale_after_seconds,
                dependency_check_interval_sec=cfg.health_dependency_check_interval_seconds,
                mysql_probe_enabled=cfg.health_mysql_probe_enabled,
                frontend_probe_enabled=cfg.health_frontend_probe_enabled,
                frontend_url=cfg.health_frontend_url,
                grafana_url=cfg.grafana_url,
                loki_url=cfg.loki_url,
                tempo_url=cfg.tempo_url,
                alloy_url=cfg.health_alloy_url,
                otel_collector_url=cfg.health_otel_collector_url,
                incident_cooldown_sec=cfg.health_incident_cooldown_seconds,
            ),
            session_factory=get_session_factory(),
            prometheus=prom,
            mysql_ping_fn=ping_database,
        )
        _health_monitor_singleton.hydrate_from_db()
    return _health_monitor_singleton


@lru_cache(maxsize=4)
def _cached_ro_evidence_adapter(
    enabled: bool,
    host: str,
    port: int,
    username: str,
    password: str,
    database: str,
    query_timeout_seconds: int,
):
    from ..invariants import ReadOnlyEvidenceDbAdapter

    return ReadOnlyEvidenceDbAdapter(
        enabled=enabled,
        host=host,
        port=port,
        username=username,
        password=password,
        database=database,
        query_timeout_seconds=query_timeout_seconds,
    )


def get_ro_evidence_adapter(cfg: Settings = Depends(get_settings)):
    return _cached_ro_evidence_adapter(
        cfg.aura_ro_evidence_enabled,
        cfg.aura_ro_db_host,
        cfg.aura_ro_db_port,
        cfg.aura_ro_db_username,
        cfg.aura_ro_db_password,
        cfg.aura_ro_db_name,
        cfg.aura_ro_query_timeout_seconds,
    )


def get_diagnostics_service(
    db: Session = Depends(get_db),
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
    loki: LokiAdapter = Depends(get_loki_adapter),
    tempo: TempoAdapter = Depends(get_tempo_adapter),
    cfg: Settings = Depends(get_settings),
) -> DiagnosticsService:
    collector = BusinessEvidenceCollector(
        gateway_base_url=cfg.invariant_gateway_url,
        prometheus=prometheus,
        db_evidence=get_ro_evidence_adapter(cfg),
        timeout_sec=cfg.telemetry_timeout_sec,
    )
    return DiagnosticsService(
        db,
        prometheus=prometheus,
        loki=loki,
        tempo=tempo,
        evidence_collector=collector,
    )


def get_invariant_service(
    db: Session = Depends(get_db),
    prometheus: PrometheusAdapter = Depends(get_prometheus_adapter),
    cfg: Settings = Depends(get_settings),
) -> InvariantService:
    collector = BusinessEvidenceCollector(
        gateway_base_url=cfg.invariant_gateway_url,
        prometheus=prometheus,
        db_evidence=get_ro_evidence_adapter(cfg),
        timeout_sec=cfg.telemetry_timeout_sec,
    )
    return InvariantService(
        db,
        prometheus=prometheus,
        collector=collector,
        cooldown_sec=cfg.invariant_cooldown_sec,
    )


_local_test_email_singleton = LocalTestEmailTransport()


def get_email_transport(cfg: Settings = Depends(get_settings)):
    if cfg.notification_email_mode == "local_test":
        return _local_test_email_singleton
    return DisabledEmailTransport()


def get_notification_service(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
) -> NotificationService:
    return NotificationService(
        db,
        email_transport=get_email_transport(cfg),
        max_retries=cfg.notification_max_retries,
        escalation_minutes=cfg.notification_escalation_minutes,
    )


def get_remediation_service(
    db: Session = Depends(get_db),
    graph: ServiceDependencyGraph = Depends(get_dependency_graph),
) -> RemediationService:
    return RemediationService(db, graph=graph)


def get_incident_workflow_service(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_settings),
    notifications: NotificationService = Depends(get_notification_service),
    rca_service: RcaService = Depends(get_rca_service),
    diagnostics_service: DiagnosticsService = Depends(get_diagnostics_service),
    remediation_service: RemediationService = Depends(get_remediation_service),
) -> IncidentWorkflowService:
    standing = frozenset(
        x.strip() for x in cfg.standing_approved_low_risk_actions.split(",") if x.strip()
    )
    return IncidentWorkflowService(
        db,
        notifications=notifications,
        rca_service=rca_service,
        diagnostics_service=diagnostics_service,
        remediation_service=remediation_service,
        auto_low_risk_enabled=cfg.auto_low_risk_simulation_enabled,
        standing_approved_actions=standing,
    )


require_viewer = require_roles(Role.VIEWER, Role.OPERATOR, Role.APPROVER, Role.ADMIN, Role.SYSTEM_AGENT)
require_monitoring_reader = require_roles(Role.VIEWER, Role.OPERATOR, Role.ADMIN, Role.SYSTEM_AGENT)
require_remediation_reader = require_roles(Role.OPERATOR, Role.APPROVER, Role.ADMIN, Role.SYSTEM_AGENT)
require_operator = require_roles(Role.OPERATOR, Role.SYSTEM_AGENT)
require_approver = require_roles(Role.APPROVER)
require_admin = require_roles(Role.ADMIN)
