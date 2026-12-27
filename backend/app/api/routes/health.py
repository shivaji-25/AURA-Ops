from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from ...core.config import Settings, get_settings
from ...database import ping_database
from ...schemas.common import DependencyStatus, HealthResponse
from ...schemas.responses import LivenessResponse
from ...services import TelemetryService
from ..deps import get_telemetry_service

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=LivenessResponse, summary="Backend process liveness probe")
def liveness(cfg: Settings = Depends(get_settings)) -> LivenessResponse:
    return LivenessResponse(status="ok", version=cfg.app_version, service=cfg.app_name)


@router.get("/health", response_model=HealthResponse, summary="Liveness and dependency readiness")
def readiness(
    response: Response,
    cfg: Settings = Depends(get_settings),
    telemetry: TelemetryService = Depends(get_telemetry_service),
) -> HealthResponse:
    db_ok, _ = ping_database()
    tel = telemetry.get_status()

    deps = DependencyStatus(
        mysql="ok" if db_ok else "down",
        prometheus="ok" if tel.prometheus == "UP" else "unavailable",
        loki="ok" if tel.loki == "UP" else "unavailable",
        tempo="ok" if tel.tempo == "UP" else "unavailable",
    )

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        overall = "degraded"
    elif tel.prometheus != "UP" or tel.loki != "UP" or tel.tempo != "UP":
        overall = "degraded"
    else:
        overall = "ok"

    return HealthResponse(
        status=overall,
        version=cfg.app_version,
        service=cfg.app_name,
        dependencies=deps,
    )
