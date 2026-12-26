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
    EvidenceService,
    IncidentService,
    InvariantScheduler,
    InvariantService,
    RcaService,
    RemediationService,
    ServiceRegistryService,
    TelemetryService,
)


def get_prometheus_adapter(cfg: Settings = Depends(get_settings)) -> PrometheusAdapter:
    return PrometheusAdapter(
        cfg.prometheus_url,
        timeout_sec=cfg.telemetry_timeout_sec,
        max_retries=cfg.telemetry_max_retries,
    )


def get_loki_adapter(cfg: Settings = Depends(get_settings)) -> LokiAdapter:
    return LokiAdapter(
        cfg.loki_url,
        timeout_sec=cfg.telemetry_timeout_sec,
        max_retries=cfg.telemetry_max_retries,
        max_limit=cfg.telemetry_max_log_limit,
    )


def get_tempo_adapter(cfg: Settings = Depends(get_settings)) -> TempoAdapter:
    return TempoAdapter(
        cfg.tempo_url,
        timeout_sec=cfg.telemetry_timeout_sec,
        max_retries=cfg.telemetry_max_retries,
        max_limit=cfg.telemetry_max_trace_limit,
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


def get_ro_evidence_adapter(cfg: Settings = Depends(get_settings)):
    from ..invariants import ReadOnlyEvidenceDbAdapter

    return ReadOnlyEvidenceDbAdapter(
        enabled=cfg.aura_ro_evidence_enabled,
        host=cfg.aura_ro_db_host,
        port=cfg.aura_ro_db_port,
        username=cfg.aura_ro_db_username,
        password=cfg.aura_ro_db_password,
        database=cfg.aura_ro_db_name,
        query_timeout_seconds=cfg.aura_ro_query_timeout_seconds,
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


def get_remediation_service(
    db: Session = Depends(get_db),
    graph: ServiceDependencyGraph = Depends(get_dependency_graph),
) -> RemediationService:
    return RemediationService(db, graph=graph)


require_viewer = require_roles(Role.VIEWER, Role.OPERATOR, Role.APPROVER, Role.ADMIN, Role.SYSTEM_AGENT)
require_operator = require_roles(Role.OPERATOR, Role.APPROVER, Role.ADMIN, Role.SYSTEM_AGENT)
require_approver = require_roles(Role.APPROVER, Role.ADMIN)
require_admin = require_roles(Role.ADMIN)
