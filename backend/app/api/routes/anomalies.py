from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ...adapters import ALLOWED_PROMETHEUS_SERVICES, METRIC_TEMPLATES
from ...core.errors import AuraAppError
from ...core.security import Principal
from ...models import EvidenceReference, Incident, RcaAnalysis, Service
from ...repositories.anomaly_repo import AnomalyRepository
from ...schemas.anomaly import (
    AnomalyDto,
    AnomalySummaryDto,
    DetectionRunRequest,
    DetectionRunResponse,
    DetectionTrainRequest,
)   
from ...schemas.common import PaginatedResponse
from ...schemas.responses import (
    AnomalyAnalyticsResponse,
    AnomalyDetailsResponse,
    AnomalyTimelineResponse,
    DetectionBaselinesResponse,
    DetectionModelsResponse,
    DetectionStatusResponse,
    DetectionTrainResponse,
)
from ...services import AnomalyService, TelemetryService
from ...services.telemetry_service import _step_for_window
from ..deps import (
    get_anomaly_service,
    get_db,
    get_detection_engine,
    get_detection_scheduler,
    get_telemetry_service,
    require_admin,
    require_monitoring_reader,
    require_operator,
)

anomalies_router = APIRouter(prefix="/anomalies", tags=["anomalies"])
detection_router = APIRouter(prefix="/detection", tags=["detection"])


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _enrich_dto(row: Any, svc_names: dict[int, str]) -> AnomalyDto:
    dto = AnomalyDto.model_validate(row)
    dto.service_name = svc_names.get(row.service_id)
    return dto


@anomalies_router.get("/summary", response_model=AnomalySummaryDto, summary="Aggregate anomaly counts")
def anomaly_summary(
    _: Principal = Depends(require_monitoring_reader),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> AnomalySummaryDto:
    return AnomalySummaryDto(**svc.get_summary())


@anomalies_router.get("/analytics", response_model=AnomalyAnalyticsResponse, summary="Full-dataset anomaly KPIs and chart distributions")
def anomaly_analytics(
    service_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    detector_name: str | None = Query(default=None),
    signal_type: str | None = Query(default=None),
    metric_or_event_key: str | None = Query(default=None),
    has_incident: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    data = AnomalyRepository(db).get_analytics(
        service_id=service_id,
        severity=severity,
        detector_name=detector_name,
        signal_type=signal_type,
        metric_or_event_key=metric_or_event_key,
        has_incident=has_incident,
        q=q,
        from_utc=_naive(from_utc),
        to_utc=_naive(to_utc),
    )
    data["checked_at"] = datetime.now(timezone.utc).isoformat()
    return data


@anomalies_router.get("/timeline", response_model=AnomalyTimelineResponse, summary="Real Prometheus metric series overlaid with anomaly markers")
def anomaly_timeline(
    service: str = Query(default="api-gateway"),
    metric_key: str = Query(default="http_latency_p95"),
    window_minutes: int = Query(default=60, ge=5, le=1440),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> dict[str, Any]:
    if service not in ALLOWED_PROMETHEUS_SERVICES:
        raise AuraAppError("INVALID_TELEMETRY_QUERY", f"Unsupported service '{service}'.", status_code=400)
    if metric_key not in METRIC_TEMPLATES:
        raise AuraAppError("INVALID_TELEMETRY_QUERY", f"Unsupported metric_key '{metric_key}'.", status_code=400)

    end = datetime.now(timezone.utc)
    start = end - timedelta(minutes=window_minutes)
    step_sec = _step_for_window(window_minutes)

    source_available = False
    points: list[dict[str, Any]] = []
    if telemetry.prometheus.health_check():
        try:
            sigs = telemetry.prometheus.query_range(service, metric_key, start_utc=start, end_utc=end, step_sec=step_sec)
            source_available = True
            for s in sigs:
                points.append(
                    {
                        "ts": s.observed_at.strftime("%H:%M"),
                        "iso": s.observed_at.isoformat(),
                        "value": float(s.metric_value) if s.metric_value is not None else None,
                    }
                )
        except Exception:
            source_available = False

    svc_row = db.query(Service).filter(Service.name == service).first()
    markers: list[dict[str, Any]] = []
    if svc_row is not None:
        anoms, _ = AnomalyRepository(db).list_filtered(
            service_id=svc_row.service_id,
            from_utc=_naive(start),
            to_utc=_naive(end),
            limit=100,
        )
        for a in anoms:
            markers.append(
                {
                    "anomaly_id": a.anomaly_id,
                    "metric_or_event_key": a.metric_or_event_key,
                    "detector_name": a.detector_name,
                    "severity": a.severity,
                    "observed_value": float(a.observed_value) if a.observed_value is not None else None,
                    "baseline_value": float(a.baseline_value) if a.baseline_value is not None else None,
                    "configured_threshold": float(a.configured_threshold) if a.configured_threshold is not None else None,
                    "ts": a.detected_at.strftime("%H:%M") if a.detected_at else None,
                    "detected_at": a.detected_at.replace(tzinfo=timezone.utc).isoformat() if a.detected_at else None,
                    "incident_id": a.incident_id,
                }
            )

    return {
        "service": service,
        "metric_key": metric_key,
        "unit": METRIC_TEMPLATES[metric_key].unit,
        "window_minutes": window_minutes,
        "step_sec": step_sec,
        "source_available": source_available,
        "points": points,
        "markers": markers,
        "grafana_url": f"http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service={service}&from=now-{window_minutes}m&to=now",
    }


@anomalies_router.get("/export", response_class=PlainTextResponse, summary="Export filtered anomalies as CSV (formula-injection safe)")
def export_anomalies_csv(
    service_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    detector_name: str | None = Query(default=None),
    signal_type: str | None = Query(default=None),
    metric_or_event_key: str | None = Query(default=None),
    has_incident: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    repo = AnomalyRepository(db)
    rows, _ = repo.list_filtered(
        service_id=service_id,
        severity=severity,
        detector_name=detector_name,
        signal_type=signal_type,
        metric_or_event_key=metric_or_event_key,
        has_incident=has_incident,
        q=q,
        from_utc=_naive(from_utc),
        to_utc=_naive(to_utc),
        limit=500,
    )
    svc_names = repo.service_names_map()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "anomaly_id", "detected_at", "service_name", "signal_type", "metric_or_event_key",
        "detector_name", "detector_version", "observed_value", "baseline_value",
        "configured_threshold", "anomaly_score", "severity", "data_quality_status",
        "incident_id", "explanation",
    ])
    for a in rows:
        writer.writerow([
            _csv_safe(a.anomaly_id),
            _csv_safe(a.detected_at.isoformat() if a.detected_at else ""),
            _csv_safe(svc_names.get(a.service_id, "")),
            _csv_safe(a.signal_type),
            _csv_safe(a.metric_or_event_key),
            _csv_safe(a.detector_name),
            _csv_safe(a.detector_version),
            _csv_safe(a.observed_value if a.observed_value is not None else ""),
            _csv_safe(a.baseline_value if a.baseline_value is not None else ""),
            _csv_safe(a.configured_threshold if a.configured_threshold is not None else ""),
            _csv_safe(a.anomaly_score if a.anomaly_score is not None else ""),
            _csv_safe(a.severity),
            _csv_safe(a.data_quality_status),
            _csv_safe(a.incident_id if a.incident_id is not None else ""),
            _csv_safe(a.explanation),
        ])
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="aura-ops-anomalies.csv"'},
    )


@anomalies_router.get("/service/{service_id}", response_model=PaginatedResponse[AnomalyDto], summary="List anomalies for a service")
def anomalies_by_service(
    service_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AnomalyDto]:
    repo = AnomalyRepository(db)
    items, total = repo.list_filtered(service_id=service_id, limit=limit, offset=offset)
    svc_names = repo.service_names_map()
    return PaginatedResponse(items=[_enrich_dto(i, svc_names) for i in items], total=total, limit=limit, offset=offset)


@anomalies_router.get("", response_model=PaginatedResponse[AnomalyDto], summary="List anomalies with filters, search, sorting & pagination")
def list_anomalies(
    service_id: int | None = Query(default=None),
    incident_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    detector_name: str | None = Query(default=None),
    signal_type: str | None = Query(default=None),
    metric_or_event_key: str | None = Query(default=None),
    has_incident: bool | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    sort_by: str = Query(default="detected_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AnomalyDto]:
    repo = AnomalyRepository(db)
    items, total = repo.list_filtered(
        service_id=service_id,
        incident_id=incident_id,
        severity=severity,
        detector_name=detector_name,
        signal_type=signal_type,
        metric_or_event_key=metric_or_event_key,
        has_incident=has_incident,
        status=status,
        q=q,
        from_utc=_naive(from_utc),
        to_utc=_naive(to_utc),
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    svc_names = repo.service_names_map()
    return PaginatedResponse(items=[_enrich_dto(i, svc_names) for i in items], total=total, limit=limit, offset=offset)


@anomalies_router.get("/{anomaly_id}/details", response_model=AnomalyDetailsResponse, summary="Full anomaly investigation drawer payload")
def get_anomaly_details(
    anomaly_id: int,
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> dict[str, Any]:
    repo = AnomalyRepository(db)
    a = repo.get_by_id(anomaly_id)
    if a is None:
        raise AuraAppError("NOT_FOUND", f"Anomaly {anomaly_id} not found.", status_code=404)
    svc_names = repo.service_names_map()
    svc_name = svc_names.get(a.service_id)
    dto = _enrich_dto(a, svc_names)

    inc = db.get(Incident, a.incident_id) if a.incident_id else None
    ev = db.get(EvidenceReference, a.evidence_id) if a.evidence_id else None
    rca = (
        db.query(RcaAnalysis)
        .filter(RcaAnalysis.incident_id == a.incident_id)
        .order_by(RcaAnalysis.iteration_no.desc())
        .first()
        if a.incident_id
        else None
    )

    obs = float(a.observed_value) if a.observed_value is not None else None
    base = float(a.baseline_value) if a.baseline_value is not None else None
    deviation = round(obs - base, 6) if (obs is not None and base is not None) else None

    end_utc = (a.detected_at.replace(tzinfo=timezone.utc) if a.detected_at else datetime.now(timezone.utc)) + timedelta(minutes=2)
    start_utc = end_utc - timedelta(minutes=12)
    now = datetime.now(timezone.utc)
    if end_utc > now:
        end_utc = now
    if end_utc <= start_utc:
        start_utc = end_utc - timedelta(minutes=10)

    logs_res = telemetry.query_logs(service=svc_name, start_utc=start_utc, end_utc=end_utc, limit=15) if svc_name else None
    traces_res = telemetry.query_traces(service=svc_name, limit=8) if svc_name else None

    grafana_url = (
        f"http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service={svc_name}&from=now-1h&to=now"
        if svc_name
        else "http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?from=now-1h&to=now"
    )

    return {
        "anomaly": dto.model_dump(mode="json"),
        "deviation": deviation,
        "grafana_url": grafana_url,
        "incident": (
            {
                "incident_id": inc.incident_id,
                "incident_key": inc.incident_key,
                "title": inc.title,
                "severity": inc.severity,
                "status": inc.status,
            }
            if inc
            else None
        ),
        "evidence": (
            {
                "evidence_id": ev.evidence_id,
                "source_type": ev.source_type,
                "stance": ev.stance,
                "summary_redacted": ev.summary_redacted,
                "trace_id": ev.trace_id,
                "observed_at": ev.observed_at.replace(tzinfo=timezone.utc).isoformat() if ev.observed_at else None,
            }
            if ev
            else None
        ),
        "rca": (
            {
                "analysis_id": rca.analysis_id,
                "iteration_no": rca.iteration_no,
                "analysis_status": rca.analysis_status,
                "ranking_version": rca.ranking_version,
            }
            if rca
            else None
        ),
        "logs": {
            "source_available": logs_res.source_available if logs_res else False,
            "entries": [
                {
                    "observed_at": lg.observed_at.isoformat(),
                    "severity": lg.severity,
                    "trace_id": lg.trace_id,
                    "message": lg.summary_redacted,
                }
                for lg in (logs_res.signals if logs_res else [])
            ],
        },
        "traces": {
            "source_available": traces_res.source_available if traces_res else False,
            "items": traces_res.traces if traces_res else [],
        },
    }


@anomalies_router.get("/{anomaly_id}", response_model=AnomalyDto, summary="Get single anomaly detail")
def get_anomaly(
    anomaly_id: int,
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
) -> AnomalyDto:
    repo = AnomalyRepository(db)
    row = repo.get_by_id(anomaly_id)
    if row is None:
        raise AuraAppError("NOT_FOUND", f"Anomaly {anomaly_id} not found.", status_code=404)
    return _enrich_dto(row, repo.service_names_map())


@detection_router.get("/status", response_model=DetectionStatusResponse, summary="Get anomaly detection engine and scheduler status")
def detection_status(
    _: Principal = Depends(require_monitoring_reader),
    engine=Depends(get_detection_engine),
    scheduler=Depends(get_detection_scheduler),
) -> dict[str, Any]:
    return {"engine": engine.metadata(), "scheduler": scheduler.status()}


@detection_router.get("/baselines", response_model=DetectionBaselinesResponse, summary="Compute rolling baseline snapshot for monitored services")
def detection_baselines(
    window_minutes: int = Query(default=15, ge=5, le=60),
    step_sec: int = Query(default=15, ge=5, le=300),
    service_name: str | None = Query(default=None),
    _: Principal = Depends(require_monitoring_reader),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> dict[str, Any]:
    return {"window_minutes": window_minutes, "baselines": svc.compute_baselines_snapshot(window_minutes=window_minutes, step_sec=step_sec, service_name=service_name)}


@detection_router.get("/models", response_model=DetectionModelsResponse, summary="List Isolation Forest model readiness and versions")
def detection_models(
    _: Principal = Depends(require_monitoring_reader),
    engine=Depends(get_detection_engine),
) -> dict[str, Any]:
    return {"models": engine.iforest.list_models()}


@detection_router.post("/run", response_model=DetectionRunResponse, summary="Trigger on-demand anomaly detection sweep")
def run_detection(
    req: DetectionRunRequest,
    principal: Principal = Depends(require_operator),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> DetectionRunResponse:
    res = svc.run_detection(
        service_names=req.service_names,
        window_minutes=req.window_minutes,
        step_sec=req.step_sec,
        principal=principal,
    )
    return DetectionRunResponse(**res)


@detection_router.post("/train", response_model=DetectionTrainResponse, summary="Train Isolation Forest models from real historical telemetry")
def train_models(
    req: DetectionTrainRequest,
    _: Principal = Depends(require_admin),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> dict[str, Any]:
    return svc.train_isolation_forest(
        service_names=req.service_names,
        window_minutes=req.window_minutes,
        step_sec=req.step_sec,
    )
