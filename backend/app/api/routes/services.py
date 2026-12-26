from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from ...core.security import Principal
from ...schemas.common import PaginatedResponse
from ...schemas.service import (
    ServiceDetailDto,
    ServiceDto,
    ServiceGraphDto,
    ServiceUpdateRequest,
)
from ...services import ServiceRegistryService
from ..deps import get_service_registry, require_admin, require_viewer

router = APIRouter(prefix="/services", tags=["services"])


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
