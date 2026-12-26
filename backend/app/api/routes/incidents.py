from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status

from ...core.security import Principal
from ...schemas.common import PaginatedResponse
from ...schemas.evidence import EvidenceCreateRequest, EvidenceDto
from ...schemas.incident import (
    IncidentCreateRequest,
    IncidentDto,
    IncidentStatusUpdateRequest,
    IncidentUpdateRequest,
)
from ...services import EvidenceService, IncidentService
from ..deps import get_evidence_service, get_incident_service, require_operator, require_viewer

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", response_model=IncidentDto, status_code=status.HTTP_201_CREATED, summary="Create manual or test incident")
def create_incident(
    req: IncidentCreateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(svc.create_incident(req, principal=principal))


@router.get("", response_model=PaginatedResponse[IncidentDto], summary="List incidents with filtering & pagination")
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    primary_service_id: int | None = Query(default=None),
    source: str | None = Query(default=None),
    run_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> PaginatedResponse[IncidentDto]:
    items, total = svc.list_incidents(
        status=status_filter,
        severity=severity,
        primary_service_id=primary_service_id,
        source=source,
        run_id=run_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[IncidentDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", response_model=IncidentDto, summary="Get single incident detail")
def get_incident(
    incident_id: int,
    _: Principal = Depends(require_viewer),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(svc.get_incident(incident_id))


@router.patch("/{incident_id}", response_model=IncidentDto, summary="Update incident metadata or status")
def update_incident(
    incident_id: int,
    req: IncidentUpdateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(svc.update_incident(incident_id, req, principal=principal))


@router.patch("/{incident_id}/status", response_model=IncidentDto, summary="Validated incident lifecycle transition")
def update_incident_status(
    incident_id: int,
    req: IncidentStatusUpdateRequest,
    principal: Principal = Depends(require_operator),
    svc: IncidentService = Depends(get_incident_service),
) -> IncidentDto:
    return IncidentDto.model_validate(
        svc.transition_status(
            incident_id,
            target_status=req.target_status,
            rationale=req.rationale,
            principal=principal,
        )
    )


@router.get("/{incident_id}/evidence", response_model=PaginatedResponse[EvidenceDto], summary="List evidence linked to an incident")
def list_incident_evidence(
    incident_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    inc_svc: IncidentService = Depends(get_incident_service),
    ev_svc: EvidenceService = Depends(get_evidence_service),
) -> PaginatedResponse[EvidenceDto]:
    inc_svc.get_incident(incident_id)
    items, total = ev_svc.list_evidence(incident_id=incident_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[EvidenceDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{incident_id}/evidence", response_model=EvidenceDto, status_code=status.HTTP_201_CREATED, summary="Link new redacted evidence to an incident")
def attach_incident_evidence(
    incident_id: int,
    req: EvidenceCreateRequest,
    response: Response,
    principal: Principal = Depends(require_operator),
    ev_svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    payload = req.model_copy(update={"incident_id": incident_id})
    item, created = ev_svc.register_evidence(payload, principal=principal)
    if not created:
        response.status_code = status.HTTP_200_OK
    return EvidenceDto.model_validate(item)
