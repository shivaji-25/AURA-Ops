from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ...core.security import Principal
from ...schemas.audit import AuditChainVerifyResponse, AuditEventDto
from ...schemas.common import PaginatedResponse
from ...services import AuditService
from ..deps import get_audit_service, require_admin, require_viewer

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=PaginatedResponse[AuditEventDto], summary="Query immutable audit trail")
def list_audit_events(
    incident_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_viewer),
    svc: AuditService = Depends(get_audit_service),
) -> PaginatedResponse[AuditEventDto]:
    items, total = svc.list_events(
        incident_id=incident_id,
        event_type=event_type,
        actor_id=actor_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[AuditEventDto.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/verify-chain", response_model=AuditChainVerifyResponse, summary="Verify SHA-256 audit hash chain integrity")
def verify_audit_chain(
    _: Principal = Depends(require_admin),
    svc: AuditService = Depends(get_audit_service),
) -> AuditChainVerifyResponse:
    intact, count, broken_id = svc.verify_chain()
    return AuditChainVerifyResponse(intact=intact, checked_count=count, first_broken_id=broken_id)
