from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ...core.security import Principal
from ...models import Anomaly, Incident
from ...schemas.common import PaginatedResponse
from ...schemas.service import (
    ServiceDetailDto,
    ServiceDto,
    ServiceGraphDto,
    ServiceUpdateRequest,
)
from ...services import ServiceRegistryService, TelemetryService
from ...services.service_health_engine import evaluate_service_health
from ..deps import get_db, get_service_registry, get_telemetry_service, require_admin, require_viewer

router = APIRouter(prefix="/services", tags=["services"])

_SVC_SUMMARY_TTL_SEC = 10.0
_svc_summary_lock = threading.Lock()
_svc_summary_cache: dict[str, tuple[float, dict[str, Any]]] = {}


@router.get("", response_model=PaginatedResponse[ServiceDto], summary="List registered CineBook services")
def list_services(
    _: Principal = Depends(require_viewer),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> PaginatedResponse[ServiceDto]:
    items = [ServiceDto.model_validate(s) for s in registry.list_services()]
    return PaginatedResponse(items=items, total=len(items), limit=len(items) or 50, offset=0)


@router.get("/graph", response_model=ServiceGraphDto, summary="Get verified CineBook service dependency graph")
def get_service_graph(
    _: Principal = Depends(require_viewer),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> ServiceGraphDto:
    return registry.get_graph()


@router.get("/health/summary", summary="Dynamic Service Health summary with grouped Prometheus metrics and freshness")
def get_services_health_summary(
    _: Principal = Depends(require_viewer),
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
        .filter(Incident.status == "OPEN")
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
                "explanation": ev_health.explanation,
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


@router.get("/{service_id}/details", summary="Full 8-tab Service Health detail payload")
def get_service_full_details(
    service_id: int,
    window_minutes: int = Query(default=15, ge=5, le=1440),
    _: Principal = Depends(require_viewer),
    registry: ServiceRegistryService = Depends(get_service_registry),
    telemetry: TelemetryService = Depends(get_telemetry_service),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = registry.get_service_detail(service_id)
    has_exp = bool((detail.telemetry_sources or {}).get("prometheus"))
    ov = telemetry.get_overview(service=detail.name, window_minutes=window_minutes) if has_exp else None

    end = datetime.now(timezone.utc)
    start = end - timedelta(minutes=window_minutes)
    threads_pts: list[dict[str, Any]] = []
    if has_exp and telemetry.prometheus.health_check():
        try:
            sigs = telemetry.prometheus.query_range(detail.name, "jvm_threads_live", start_utc=start, end_utc=end, step_sec=60)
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

    logs_res = telemetry.query_logs(service=detail.name, start_utc=start, end_utc=end, limit=25)
    traces_res = telemetry.query_traces(service=detail.name, limit=15)

    return {
        "service": detail.model_dump(),
        "window_minutes": window_minutes,
        "grafana_url": f"http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service={detail.name}",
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
                    "message": lg.message_redacted,
                }
                for lg in logs_res.signals
            ],
        },
        "traces": {
            "source_available": traces_res.source_available,
            "items": traces_res.traces,
        },
        "scrape_availability_history": {
            "label": "SCRAPE_AVAILABILITY",
            "current_status": detail.health_status,
            "last_seen_at": detail.last_seen_at.isoformat() if detail.last_seen_at else None,
            "note": "Historical uptime is not fabricated; showing latest Prometheus scrape availability.",
        },
    }


@router.post("/sync", summary="Idempotently synchronize verified CineBook services & live health")
def sync_services(
    refresh_health: bool = True,
    _: Principal = Depends(require_admin),
    registry: ServiceRegistryService = Depends(get_service_registry),
) -> dict[str, Any]:
    return registry.sync_registry(refresh_health=refresh_health)


@router.get("/{service_id}", response_model=ServiceDetailDto, summary="Get single service details and neighbors")
def get_service(
    service_id: int,
    _: Principal = Depends(require_viewer),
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
