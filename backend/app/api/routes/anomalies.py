from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query

from ...core.security import Principal
from ...schemas.anomaly import (
    AnomalyDto,
    AnomalySummaryDto,
    DetectionRunRequest,
    DetectionRunResponse,
    DetectionTrainRequest,
)
from ...schemas.common import PaginatedResponse
from ...services import AnomalyService
from ..deps import (
    get_anomaly_service,
    get_detection_engine,
    get_detection_scheduler,
    require_admin,
    require_operator,
    require_viewer,
)

anomalies_router = APIRouter(prefix="/anomalies", tags=["anomalies"])
detection_router = APIRouter(prefix="/detection", tags=["detection"])


@anomalies_router.get("/summary", response_model=AnomalySummaryDto, summary="Aggregate anomaly counts")
def anomaly_summary(
    _: Principal = Depends(require_viewer),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> AnomalySummaryDto:
    return AnomalySummaryDto(**svc.get_summary())


@anomalies_router.get("/service/{service_id}", response_model=PaginatedResponse[AnomalyDto], summary="List anomalies for a service")
def anomalies_by_service(
    service_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> PaginatedResponse[AnomalyDto]:
    items, total = svc.list_anomalies(service_id=service_id, limit=limit, offset=offset)
    return PaginatedResponse(items=[AnomalyDto.model_validate(i) for i in items], total=total, limit=limit, offset=offset)


@anomalies_router.get("", response_model=PaginatedResponse[AnomalyDto], summary="List anomalies with filters")
def list_anomalies(
    service_id: int | None = Query(default=None),
    incident_id: int | None = Query(default=None),
    severity: str | None = Query(default=None),
    detector_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> PaginatedResponse[AnomalyDto]:
    items, total = svc.list_anomalies(
        service_id=service_id,
        incident_id=incident_id,
        severity=severity,
        detector_name=detector_name,
        status=status,
        from_utc=from_utc.replace(tzinfo=None) if from_utc else None,
        to_utc=to_utc.replace(tzinfo=None) if to_utc else None,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(items=[AnomalyDto.model_validate(i) for i in items], total=total, limit=limit, offset=offset)


@anomalies_router.get("/{anomaly_id}", response_model=AnomalyDto, summary="Get single anomaly detail")
def get_anomaly(
    anomaly_id: int,
    _: Principal = Depends(require_viewer),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> AnomalyDto:
    return AnomalyDto.model_validate(svc.get_anomaly(anomaly_id))


@detection_router.get("/status", summary="Get anomaly detection engine and scheduler status")
def detection_status(
    _: Principal = Depends(require_viewer),
    engine=Depends(get_detection_engine),
    scheduler=Depends(get_detection_scheduler),
) -> dict[str, Any]:
    return {"engine": engine.metadata(), "scheduler": scheduler.status()}


@detection_router.get("/baselines", summary="Compute rolling baseline snapshot for monitored services")
def detection_baselines(
    window_minutes: int = Query(default=15, ge=5, le=60),
    step_sec: int = Query(default=15, ge=5, le=300),
    service_name: str | None = Query(default=None),
    _: Principal = Depends(require_viewer),
    svc: AnomalyService = Depends(get_anomaly_service),
) -> dict[str, Any]:
    return {"window_minutes": window_minutes, "baselines": svc.compute_baselines_snapshot(window_minutes=window_minutes, step_sec=step_sec, service_name=service_name)}


@detection_router.get("/models", summary="List Isolation Forest model readiness and versions")
def detection_models(
    _: Principal = Depends(require_viewer),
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


@detection_router.post("/train", summary="Train Isolation Forest models from real historical telemetry")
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
