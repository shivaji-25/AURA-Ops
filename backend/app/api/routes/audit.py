from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ...core.security import Principal
from ...database import get_db
from ...models.audit import AuditEvent
from ...schemas.audit import AuditChainVerifyResponse, AuditEventDto
from ...schemas.common import PaginatedResponse
from ...schemas.responses import AuditSummaryResponse
from ...services import AuditService
from ..deps import get_audit_service, require_admin

router = APIRouter(prefix="/audit", tags=["audit"])

_SUCCESS_OUTCOMES = frozenset({"SUCCESS", "PASSED", "APPROVED", "VERIFIED_SUCCESS", "ALLOWED_FOR_SIMU", "ALLOWED"})
_FAILED_OUTCOMES = frozenset({"FAILED", "DENIED", "ERROR", "BLOCKED"})


def _naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _audit_filters(
    *,
    incident_id: int | None = None,
    event_type: str | None = None,
    entity_type: str | None = None,
    actor_id: str | None = None,
    outcome: str | None = None,
    actor_kind: str | None = None,
    q: str | None = None,
    start_utc: datetime | None = None,
    end_utc: datetime | None = None,
) -> list[Any]:
    conds: list[Any] = []
    if incident_id is not None:
        conds.append(AuditEvent.incident_id == incident_id)
    if event_type and event_type != "ALL":
        conds.append(AuditEvent.event_type == event_type)
    if entity_type and entity_type != "ALL":
        conds.append(AuditEvent.entity_type == entity_type)
    if actor_id and actor_id.strip():
        conds.append(AuditEvent.actor_id.ilike(f"%{actor_id.strip()}%"))
    if outcome and outcome != "ALL":
        if outcome == "SUCCESS_GROUP":
            conds.append(AuditEvent.outcome.in_(tuple(_SUCCESS_OUTCOMES)))
        elif outcome == "FAILED_GROUP":
            conds.append(AuditEvent.outcome.in_(tuple(_FAILED_OUTCOMES)))
        else:
            conds.append(AuditEvent.outcome == outcome)
    if actor_kind == "SYSTEM":
        conds.append(AuditEvent.actor_role == "SYSTEM_AGENT")
    elif actor_kind == "USER":
        conds.append(AuditEvent.actor_role != "SYSTEM_AGENT")
    if start_utc is not None:
        conds.append(AuditEvent.created_at >= _naive_utc(start_utc))
    if end_utc is not None:
        conds.append(AuditEvent.created_at <= _naive_utc(end_utc))
    if q and q.strip():
        term = f"%{q.strip()}%"
        or_conds = [
            AuditEvent.event_type.ilike(term),
            AuditEvent.actor_id.ilike(term),
            AuditEvent.entity_type.ilike(term),
            AuditEvent.entity_id.ilike(term),
            AuditEvent.outcome.ilike(term),
        ]
        if q.strip().isdigit():
            or_conds.append(AuditEvent.audit_id == int(q.strip()))
            or_conds.append(AuditEvent.incident_id == int(q.strip()))
        conds.append(or_(*or_conds))
    return conds


@router.get("/summary", response_model=AuditSummaryResponse, summary="Full-dataset audit summary counts across filtered records")
def audit_summary(
    incident_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    actor_kind: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AuditSummaryResponse:
    conds = _audit_filters(
        incident_id=incident_id,
        event_type=event_type,
        entity_type=entity_type,
        actor_id=actor_id,
        outcome=outcome,
        actor_kind=actor_kind,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
    )
    total_st = select(func.count(AuditEvent.audit_id))
    succ_st = select(func.count(AuditEvent.audit_id)).where(AuditEvent.outcome.in_(tuple(_SUCCESS_OUTCOMES)))
    fail_st = select(func.count(AuditEvent.audit_id)).where(AuditEvent.outcome.in_(tuple(_FAILED_OUTCOMES)))
    sys_st = select(func.count(AuditEvent.audit_id)).where(AuditEvent.actor_role == "SYSTEM_AGENT")
    usr_st = select(func.count(AuditEvent.audit_id)).where(AuditEvent.actor_role != "SYSTEM_AGENT")
    out_st = select(AuditEvent.outcome, func.count(AuditEvent.audit_id)).group_by(AuditEvent.outcome)
    mod_st = select(AuditEvent.entity_type, func.count(AuditEvent.audit_id)).group_by(AuditEvent.entity_type)

    if conds:
        total_st = total_st.where(*conds)
        succ_st = succ_st.where(*conds)
        fail_st = fail_st.where(*conds)
        sys_st = sys_st.where(*conds)
        usr_st = usr_st.where(*conds)
        out_st = out_st.where(*conds)
        mod_st = mod_st.where(*conds)

    return AuditSummaryResponse(
        total=int(db.scalar(total_st) or 0),
        success_count=int(db.scalar(succ_st) or 0),
        failed_count=int(db.scalar(fail_st) or 0),
        system_count=int(db.scalar(sys_st) or 0),
        user_count=int(db.scalar(usr_st) or 0),
        by_outcome={str(k): int(v) for k, v in db.execute(out_st).all()},
        by_module={str(k): int(v) for k, v in db.execute(mod_st).all()},
        checked_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/export", response_class=PlainTextResponse, summary="Export filtered audit events as formula-safe UTF-8 CSV (no hashes/secrets)")
def export_audit_csv(
    incident_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    actor_kind: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=1000),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    conds = _audit_filters(
        incident_id=incident_id,
        event_type=event_type,
        entity_type=entity_type,
        actor_id=actor_id,
        outcome=outcome,
        actor_kind=actor_kind,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
    )
    stmt = select(AuditEvent)
    if conds:
        stmt = stmt.where(*conds)
    rows = db.scalars(stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.audit_id.desc()).limit(limit)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["audit_id", "created_at_utc", "actor_id", "actor_role", "module", "action", "entity_id", "incident_id", "outcome"])
    for r in rows:
        dt = r.created_at.replace(tzinfo=timezone.utc) if r.created_at and r.created_at.tzinfo is None else r.created_at
        writer.writerow([
            r.audit_id,
            dt.isoformat() if dt else "",
            _csv_safe(r.actor_id),
            _csv_safe(r.actor_role),
            _csv_safe(r.entity_type),
            _csv_safe(r.event_type),
            _csv_safe(r.entity_id),
            r.incident_id if r.incident_id is not None else "",
            _csv_safe(r.outcome),
        ])
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="aura-ops-audit-history.csv"'},
    )


@router.get("", response_model=PaginatedResponse[AuditEventDto], summary="Query immutable audit trail")
def list_audit_events(
    incident_id: int | None = Query(default=None),
    event_type: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    actor_kind: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    start_utc: datetime | None = Query(default=None),
    end_utc: datetime | None = Query(default=None),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventDto]:
    conds = _audit_filters(
        incident_id=incident_id,
        event_type=event_type,
        entity_type=entity_type,
        actor_id=actor_id,
        outcome=outcome,
        actor_kind=actor_kind,
        q=q,
        start_utc=start_utc,
        end_utc=end_utc,
    )
    count_st = select(func.count(AuditEvent.audit_id))
    list_st = select(AuditEvent)
    if conds:
        count_st = count_st.where(*conds)
        list_st = list_st.where(*conds)
    total = int(db.scalar(count_st) or 0)
    if sort_dir.lower() == "asc":
        list_st = list_st.order_by(AuditEvent.created_at.asc(), AuditEvent.audit_id.asc())
    else:
        list_st = list_st.order_by(AuditEvent.created_at.desc(), AuditEvent.audit_id.desc())
    items = list(db.scalars(list_st.limit(limit).offset(offset)).all())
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
    return AuditChainVerifyResponse(**svc.verify_chain_detailed())
