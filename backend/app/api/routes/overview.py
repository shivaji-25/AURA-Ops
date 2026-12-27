from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.security import Principal
from ...schemas.responses import OverviewActivityResponse, OverviewSummaryResponse
from ...services.overview_service import OverviewService
from ...services.realtime_health_monitor import RealtimeHealthMonitor
from ..deps import get_db, get_health_monitor, require_monitoring_reader

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("/summary", response_model=OverviewSummaryResponse, summary="Lightweight System Overview KPI and dependency summary")
def get_overview_summary(
    window_minutes: int = Query(default=15, ge=5, le=1440, description="Time window in minutes for recent anomaly counts."),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> OverviewSummaryResponse:
    return OverviewSummaryResponse.model_validate(OverviewService(db, monitor).get_summary(window_minutes=window_minutes))


@router.get("/activity", response_model=OverviewActivityResponse, summary="Recent incidents, anomalies, and pending approvals for System Overview")
def get_overview_activity(
    limit: int = Query(default=8, ge=1, le=25, description="Maximum number of recent incidents and anomalies to return."),
    _: Principal = Depends(require_monitoring_reader),
    db: Session = Depends(get_db),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> OverviewActivityResponse:
    return OverviewActivityResponse.model_validate(OverviewService(db, monitor).get_activity(limit=limit))
