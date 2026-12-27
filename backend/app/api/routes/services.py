from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ...core.security import Principal
from ...models import Anomaly, AuditEvent, Incident
from ...schemas.common import PaginatedResponse
from ...schemas.responses import (
    LiveHealthSnapshotResponse,
    ServiceFullDetailsResponse,
    ServiceHealthHistoryResponse,
    ServicesHealthSummaryResponse,
    ServicesSyncResponse,
    SingleServiceHealthResponse,
)
from ...schemas.service import (
    ServiceDetailDto,
    ServiceDto,
    ServiceGraphDto,
    ServiceUpdateRequest,
)
from ...services import RealtimeHealthMonitor, ServiceRegistryService, TelemetryService
from ...services.overview_service import _EXCLUDED_TEST_SOURCES, _OPEN_INCIDENT_STATUSES
from ...services.service_health_engine import evaluate_service_health
from ...services.telemetry_service import _step_for_window
from ..deps import get_db, get_health_monitor, get_service_registry, get_telemetry_service, require_admin, require_monitoring_reader

router = APIRouter(prefix="/services", tags=["services"])

_SVC_SUMMARY_TTL_SEC = 3.0
_svc_summary_lock = threading.Lock()
_svc_summary_cache: dict[str, tuple[float, dict[str, Any]]] = {}


@router.get("", response_model=PaginatedResponse[ServiceDto], summary="List registered CineBook services")
def list_services(
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> PaginatedResponse[ServiceDto]:
    items = [ServiceDto.model_validate(s) for s in registry.list_services()]
    return PaginatedResponse(items=items, total=len(items), limit=len(items) or 50, offset=0)


@router.get("/graph", response_model=ServiceGraphDto, summary="Get verified CineBook service dependency graph")
def get_service_graph(
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> ServiceGraphDto:
    return registry.get_graph()


@router.get("/health/live", response_model=LiveHealthSnapshotResponse, summary="Lightweight cached real-time service health snapshot")
def get_services_health_live(
    _: Principal = Depends(require_monitoring_reader),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> dict[str, Any]:
    return monitor.get_snapshot()


@router.get("/health/summary", response_model=ServicesHealthSummaryResponse, summary="Dynamic Service Health summary with grouped Prometheus metrics and freshness")
def get_services_health_summary(
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
    telemetry: TelemetryService = Depends(get_telemetry_service),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prom_url = getattr(telemetry.prometheus._client, "base_url", "")
    now_mono = time.monotonic()
    with _svc_summary_lock:
        cached = _svc_summary_cache.get(prom_url)
        if cached and (now_mono - cached[0]) < _SVC_SUMMARY_TTL_SEC:
            return cached[1]

    svcs = registry.list_services()
    prom_up = telemetry.prometheus.health_check()
    target_statuses: dict[str, str] = {}
    g_cpu: dict[str, float | None] = {}
    g_heap: dict[str, float | None] = {}
    g_heap_max: dict[str, float | None] = {}
    g_req: dict[str, float | None] = {}
    g_err: dict[str, float | None] = {}
    g_p95: dict[str, float | None] = {}
    g_db_act: dict[str, float | None] = {}
    g_db_max: dict[str, float | None] = {}

    if prom_up:
        try:
            target_statuses = telemetry.prometheus.get_targets_health()
        except Exception:
            target_statuses = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_cpu = pool.submit(telemetry.prometheus.query_instant_all_services, "process_cpu_usage")
            f_heap = pool.submit(telemetry.prometheus.query_instant_all_services, "jvm_heap_used_bytes")
            f_hmax = pool.submit(telemetry.prometheus.query_instant_all_services, "jvm_heap_max_bytes")
            f_req = pool.submit(telemetry.prometheus.query_instant_all_services, "http_request_rate")
            f_err = pool.submit(telemetry.prometheus.query_instant_all_services, "http_error_rate")
            f_p95 = pool.submit(telemetry.prometheus.query_instant_all_services, "http_latency_p95")
            f_dba = pool.submit(telemetry.prometheus.query_instant_all_services, "hikaricp_connections_active")
            f_dbm = pool.submit(telemetry.prometheus.query_instant_all_services, "hikaricp_connections_max")
            for fut, dest in (
                (f_cpu, g_cpu), (f_heap, g_heap), (f_hmax, g_heap_max), (f_req, g_req),
                (f_err, g_err), (f_p95, g_p95), (f_dba, g_db_act), (f_dbm, g_db_max),
            ):
                try:
                    dest.update(fut.result())
                except Exception:
                    pass

    inc_counts = dict(
        db.query(Incident.primary_service_id, func.count(Incident.incident_id))
        .filter(
            Incident.status.in_(_OPEN_INCIDENT_STATUSES),
            Incident.source.notin_(_EXCLUDED_TEST_SOURCES),
            or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")),
        )
        .group_by(Incident.primary_service_id)
        .all()
    )
    anom_counts = dict(
        db.query(Anomaly.service_id, func.count(Anomaly.anomaly_id))
        .filter(Anomaly.status == "ACTIVE")
        .group_by(Anomaly.service_id)
        .all()
    )

    items: list[dict[str, Any]] = []
    counts = {"total": len(svcs), "healthy": 0, "degraded": 0, "down": 0, "unknown": 0}
    for s in svcs:
        has_exp = bool((s.telemetry_sources or {}).get("prometheus"))
        cv = g_cpu.get(s.name)
        hv = g_heap.get(s.name)
        hm = g_heap_max.get(s.name)
        rv = g_req.get(s.name)
        ev = g_err.get(s.name)
        lv = g_p95.get(s.name)
        da = g_db_act.get(s.name)
        dm = g_db_max.get(s.name)

        cpu_pct = round(cv * 100.0, 2) if cv is not None else None
        heap_mb = round(hv / (1024 * 1024), 1) if hv is not None else None
        heap_pct = round((hv / hm) * 100.0, 2) if (hv is not None and hm and hm > 0) else None
        req_rate = round(rv, 3) if rv is not None else None
        p95_ms = round(lv * 1000.0, 2) if lv is not None else None
        err_ratio = round((ev / rv) * 100.0, 2) if (ev is not None and rv is not None and rv > 0) else (0.0 if rv == 0.0 else None)
        db_pool_pct = round((da / dm) * 100.0, 2) if (da is not None and dm and dm > 0) else None
        act_inc = int(inc_counts.get(s.service_id, 0))
        act_anom = int(anom_counts.get(s.service_id, 0))

        ev_health = evaluate_service_health(
            service_id=s.service_id,
            name=s.name,
            has_prometheus_exporter=has_exp,
            prometheus_available=prom_up,
            target_status=target_statuses.get(s.name, s.health_status),
            last_seen_at=s.last_seen_at,
            error_ratio_pct=err_ratio,
            p95_ms=p95_ms,
            heap_pct=heap_pct,
            db_pool_pct=db_pool_pct,
            active_incidents=act_inc,
        )
        if ev_health.status == "UP":
            counts["healthy"] += 1
        elif ev_health.status == "DEGRADED":
            counts["degraded"] += 1
        elif ev_health.status == "DOWN":
            counts["down"] += 1
        else:
            counts["unknown"] += 1

        explanation = ev_health.explanation
        if not has_exp:
            explanation = (
                "No Prometheus exporter configured for this component; Prometheus-only status is UNKNOWN. "
                "Direct HTTP/MySQL probe status is reported via /api/v1/services/health/live."
            )

        items.append(
            {
                "service_id": s.service_id,
                "name": s.name,
                "service_type": s.service_type,
                "port": s.port,
                "gateway_route": s.gateway_route,
                "is_internal_only": s.is_internal_only,
                "criticality_tier": s.criticality_tier,
                "health_status": ev_health.status,
                "freshness": ev_health.freshness,
                "explanation": explanation,
                "available_evidence": ev_health.available_evidence,
                "missing_evidence": ev_health.missing_evidence,
                "cpu_pct": cpu_pct,
                "heap_mb": heap_mb,
                "heap_pct": heap_pct,
                "req_rate": req_rate,
                "p95_ms": p95_ms,
                "error_ratio_pct": err_ratio,
                "db_pool_pct": db_pool_pct,
                "active_incidents": act_inc,
                "active_anomalies": act_anom,
                "last_seen_at": s.last_seen_at.isoformat() if s.last_seen_at else None,
            }
        )

    payload = {
        "counts": counts,
        "prometheus_available": prom_up,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "grafana_url": "http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability",
        "items": items,
    }
    with _svc_summary_lock:
        _svc_summary_cache[prom_url] = (time.monotonic(), payload)
    return payload


def _load_service_health_history(db: Session, service_id: int, limit: int = 30) -> list[dict[str, Any]]:
    rows = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.entity_type == "service",
            AuditEvent.entity_id == str(service_id),
            AuditEvent.event_type == "SERVICE_HEALTH_CHANGED",
        )
        .order_by(AuditEvent.audit_id.desc())
        .limit(limit)
        .all()
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        meta = r.metadata_json if isinstance(getattr(r, "metadata_json", None), dict) else {}
        ts = getattr(r, "created_at", None) or getattr(r, "timestamp", None)
        out.append(
            {
                "audit_id": r.audit_id,
                "service_id": service_id,
                "service_name": meta.get("service_name"),
                "previous_status": meta.get("previous_status"),
                "new_status": meta.get("new_status"),
                "health_reason": meta.get("health_reason"),
                "health_source": meta.get("health_source"),
                "telemetry_freshness": meta.get("telemetry_freshness"),
                "downtime_seconds": meta.get("downtime_seconds"),
                "incident_id": r.incident_id,
                "observed_at": ts.isoformat() if ts else None,
            }
        )
    return out


@router.get("/{service_id}/health", response_model=SingleServiceHealthResponse, summary="Lightweight live health snapshot for a single service")
def get_single_service_health(
    service_id: int,
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> dict[str, Any]:
    detail = registry.get_service_detail(service_id)
    snap = monitor.get_snapshot()
    match = next((x for x in snap["items"] if x["service_id"] == service_id or x["service_name"] == detail.name), None)
    return {
        "service_id": service_id,
        "service_name": detail.name,
        "snapshot_at": snap["snapshot_at"],
        "prometheus_available": snap["prometheus_available"],
        "health": match or {
            "service_id": service_id,
            "service_name": detail.name,
            "health_status": detail.health_status,
            "health_reason": "No live snapshot entry yet.",
            "health_source": "mysql_registry",
            "telemetry_freshness": "STALE",
            "last_checked_at": None,
            "last_success_at": detail.last_seen_at.isoformat() if detail.last_seen_at else None,
            "last_failure_at": None,
            "consecutive_failures": 0,
            "consecutive_successes": 0,
        },
        "potential_impact": snap["impact_map"].get(detail.name),
    }


@router.get("/{service_id}/history", response_model=ServiceHealthHistoryResponse, summary="Persisted health status transitions and scrape availability for a service")
def get_service_health_history(
    service_id: int,
    limit: int = Query(default=30, ge=1, le=100),
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = registry.get_service_detail(service_id)
    transitions = _load_service_health_history(db, service_id, limit=limit)
    snap = monitor.get_snapshot()
    live = next((x for x in snap["items"] if x["service_name"] == detail.name), None)
    return {
        "service_id": service_id,
        "service_name": detail.name,
        "label": "SCRAPE_AVAILABILITY",
        "current_status": live["health_status"] if live else detail.health_status,
        "last_seen_at": (live["last_success_at"] if live else (detail.last_seen_at.isoformat() if detail.last_seen_at else None)),
        "transitions": transitions,
        "note": "Real persisted SERVICE_HEALTH_CHANGED transitions only; historical uptime percentages are not fabricated.",
    }


@router.get("/{service_id}/details", response_model=ServiceFullDetailsResponse, summary="Full 8-tab Service Health detail payload")
def get_service_full_details(
    service_id: int,
    window_minutes: int = Query(default=15, ge=5, le=1440),
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
    telemetry: TelemetryService = Depends(get_telemetry_service),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = registry.get_service_detail(service_id)
    has_exp = bool((detail.telemetry_sources or {}).get("prometheus"))
    ov = telemetry.get_overview(service=detail.name, window_minutes=window_minutes) if has_exp else None

    end = datetime.now(timezone.utc)
    start = end - timedelta(minutes=window_minutes)
    step_sec = _step_for_window(window_minutes)
    threads_pts: list[dict[str, Any]] = []
    if has_exp and telemetry.prometheus.health_check():
        try:
            sigs = telemetry.prometheus.query_range(detail.name, "jvm_threads_live", start_utc=start, end_utc=end, step_sec=step_sec)
            threads_pts = [{"ts": s.observed_at.strftime("%H:%M"), "value": float(s.metric_value)} for s in sigs if s.metric_value is not None]
        except Exception:
            threads_pts = []

    incidents = [
        {
            "incident_id": i.incident_id,
            "incident_key": i.incident_key,
            "title": i.title,
            "severity": i.severity,
            "status": i.status,
            "source": i.source,
            "started_at": i.started_at.isoformat() if i.started_at else None,
        }
        for i in db.query(Incident).filter(Incident.primary_service_id == service_id).order_by(Incident.started_at.desc()).limit(15).all()
    ]
    anomalies = [
        {
            "anomaly_id": a.anomaly_id,
            "detector_name": a.detector_name,
            "metric_or_event_key": a.metric_or_event_key,
            "observed_value": float(a.observed_value) if a.observed_value is not None else None,
            "baseline_value": float(a.baseline_value) if a.baseline_value is not None else None,
            "severity": a.severity,
            "detected_at": a.detected_at.isoformat() if a.detected_at else None,
        }
        for a in db.query(Anomaly).filter(Anomaly.service_id == service_id).order_by(Anomaly.detected_at.desc()).limit(15).all()
    ]

    logs_res = telemetry.query_logs(service=detail.name, start_utc=start, end_utc=end, limit=30)
    traces_res = telemetry.query_traces(service=detail.name, limit=15)
    transitions = _load_service_health_history(db, service_id, limit=30)

    snap = monitor.get_snapshot()
    live_by_name = {x["service_name"]: x for x in snap["items"]}
    live_self = live_by_name.get(detail.name)
    dependency_health = {
        "upstream": [
            {"name": name, "health_status": (live_by_name.get(name) or {}).get("health_status", "UNKNOWN")}
            for name in detail.upstream_services
        ],
        "downstream": [
            {"name": name, "health_status": (live_by_name.get(name) or {}).get("health_status", "UNKNOWN")}
            for name in detail.downstream_services
        ],
        "potential_impact": snap["impact_map"].get(detail.name),
    }

    return {
        "service": detail.model_dump(),
        "health_live": live_self,
        "dependency_health": dependency_health,
        "window_minutes": window_minutes,
        "step_sec": step_sec,
        "grafana_url": f"http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service={detail.name}&from=now-{window_minutes}m&to=now",
        "series": {**(ov["series"] if ov else {}), "jvm_threads_live": threads_pts},
        "incidents": incidents,
        "anomalies": anomalies,
        "logs": {
            "source_available": logs_res.source_available,
            "entries": [
                {
                    "observed_at": lg.observed_at.isoformat(),
                    "severity": lg.severity,
                    "trace_id": lg.trace_id,
                    "span_id": lg.span_id,
                    "message": lg.summary_redacted,
                }
                for lg in logs_res.signals
            ],
        },
        "traces": {
            "source_available": traces_res.source_available,
            "items": traces_res.traces,
        },
        "health_history": transitions,
        "scrape_availability_history": {
            "label": "SCRAPE_AVAILABILITY",
            "current_status": live_self["health_status"] if live_self else detail.health_status,
            "last_seen_at": (live_self["last_success_at"] if live_self else (detail.last_seen_at.isoformat() if detail.last_seen_at else None)),
            "note": "Historical uptime is not fabricated; showing real persisted transitions and latest scrape availability.",
        },
    }


@router.post("/sync", response_model=ServicesSyncResponse, summary="Idempotently synchronize verified CineBook services & live health")
def sync_services(
    refresh_health: bool = True,
    _: Principal = Depends(require_admin),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> dict[str, Any]:
    return registry.sync_registry(refresh_health=refresh_health)


@router.get("/{service_id}", response_model=ServiceDetailDto, summary="Get single service details and neighbors")
def get_service(
    service_id: int,
    _: Principal = Depends(require_monitoring_reader),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> ServiceDetailDto:
    return registry.get_service_detail(service_id)


@router.patch("/{service_id}", response_model=ServiceDto, summary="Update service criticality or internal flag")
def update_service(
    service_id: int,
    req: ServiceUpdateRequest,
    _: Principal = Depends(require_admin),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> ServiceDto:
    updated = registry.update_metadata(
        service_id,
        criticality_tier=req.criticality_tier,
        is_internal_only=req.is_internal_only,
    )
    return ServiceDto.model_validate(updated)
