from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.security import Principal
from ...services.overview_service import OverviewService
from ...services.realtime_health_monitor import RealtimeHealthMonitor
from ..deps import get_db, get_health_monitor, require_viewer

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("/summary", summary="Lightweight System Overview KPI and dependency summary")
def get_overview_summary(
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> dict[str, Any]:
    return OverviewService(db, monitor).get_summary()


@router.get("/activity", summary="Recent incidents, anomalies, and pending approvals for System Overview")
def get_overview_activity(
    limit: int = Query(default=8, ge=1, le=25),
    _: Principal = Depends(require_viewer),
    db: Session = Depends(get_db),
    monitor: RealtimeHealthMonitor = Depends(get_health_monitor),
) -> dict[str, Any]:
    return OverviewService(db, monitor).get_activity(limit=limit)
