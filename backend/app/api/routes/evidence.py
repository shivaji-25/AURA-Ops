from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status

from ...core.security import Principal
from ...schemas.common import PaginatedResponse
from ...schemas.evidence import EvidenceCreateRequest, EvidenceDto
from ...services import EvidenceService
from ..deps import get_evidence_service, require_operator, require_viewer

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.post("", response_model=EvidenceDto, status_code=status.HTTP_201_CREATED, summary="Register redacted evidence reference")
def register_evidence(
    req: EvidenceCreateRequest,
    response: Response,
    principal: Principal = Depends(require_operator),
    svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    item, created = svc.register_evidence(req, principal=principal)
    if not created:
        response.status_code = status.HTTP_200_OK
    return EvidenceDto.model_validate(item)


@router.get("", response_model=PaginatedResponse[EvidenceDto], summary="List redacted evidence references")
def list_evidence(
    incident_id: int | None = Query(default=None),
    service_id: int | None = Query(default=None),
    source_type: str | None = Query(default=None),
    stance: str | None = Query(default=None),
    from_utc: datetime | None = Query(default=None),
    to_utc: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> PaginatedResponse[EvidenceDto]:
    items, total = svc.list_evidence(
        incident_id=incident_id,
        service_id=service_id,
        source_type=source_type,
        stance=stance,
        from_utc=from_utc,
        to_utc=to_utc,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[EvidenceDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{evidence_id}", response_model=EvidenceDto, summary="Get single evidence reference")
def get_evidence(
    evidence_id: int,
    _: Principal = Depends(require_viewer),
    svc: EvidenceService = Depends(get_evidence_service),
) -> EvidenceDto:
    return EvidenceDto.model_validate(svc.get_evidence(evidence_id))
