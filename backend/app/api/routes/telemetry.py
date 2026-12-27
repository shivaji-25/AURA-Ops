from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from ...adapters import METRIC_TEMPLATES
from ...core.security import Principal
from ...schemas.responses import TelemetryOverviewResponse
from ...schemas.telemetry import (
    LogsQueryResponse,
    MetricsQueryResponse,
    TelemetryStatusResponse,
    TracesQueryResponse,
)
from ...services import TelemetryService
from ..deps import get_telemetry_service, require_monitoring_reader

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.get("/status", response_model=TelemetryStatusResponse, summary="Check observability backend reachability")
def telemetry_status(
    _: Principal = Depends(require_monitoring_reader),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> TelemetryStatusResponse:
    return telemetry.get_status()


@router.get("/overview", response_model=TelemetryOverviewResponse, summary="Aggregated telemetry series, service matrix, and recent errors for System Overview")
def telemetry_overview(
    service: str = Query(default="api-gateway"),
    window_minutes: int = Query(default=15, ge=5, le=1440),
    _: Principal = Depends(require_monitoring_reader),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> dict:
    return telemetry.get_overview(service=service, window_minutes=window_minutes)


@router.get("/metric-templates", summary="List approved allowlisted metric template keys")
def list_metric_templates(_: Principal = Depends(require_monitoring_reader)) -> dict[str, list[dict[str, str]]]:
    return {
        "templates": [
            {"key": t.key, "unit": t.unit, "description": t.description}
            for t in METRIC_TEMPLATES.values()
        ]
    }


@router.get("/metrics", response_model=MetricsQueryResponse, summary="Retrieve normalized Prometheus metrics")
def get_metrics(
    service: str = Query(..., description="Verified CineBook Spring Boot service name"),
    metric_key: str = Query(default="http_requests_total", description="Allowlisted metric template key"),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    step_sec: int = Query(default=15, ge=5, le=300),
    _: Principal = Depends(require_monitoring_reader),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> MetricsQueryResponse:
    return telemetry.query_metrics(
        service=service,
        metric_key=metric_key,
        start_utc=start_utc,
        end_utc=end_utc,
        step_sec=step_sec,
    )


@router.get("/logs", response_model=LogsQueryResponse, summary="Retrieve sanitized Loki logs with trace correlation")
def get_logs(
    service: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    _: Principal = Depends(require_monitoring_reader),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> LogsQueryResponse:
    return telemetry.query_logs(
        service=service,
        severity=severity,
        trace_id=trace_id,
        start_utc=start_utc,
        end_utc=end_utc,
        limit=limit,
    )


@router.get("/traces", response_model=TracesQueryResponse, summary="Retrieve distributed traces directly from Tempo")
def get_traces(
    service: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=20),
    _: Principal = Depends(require_monitoring_reader),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> TracesQueryResponse:
    return telemetry.query_traces(service=service, trace_id=trace_id, limit=limit)
