from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.remediation import RecoveryApproval
from ..models.root_cause_candidate import RcaAnalysis
from ..models.service import Service

OPEN_LIFECYCLE_STATUSES = ("OPEN", "AWAITING_APPROVAL", "ESCALATED")
ACTIVE_LIFECYCLE_STATUSES = ("OPEN", "INVESTIGATING", "AWAITING_APPROVAL", "REMEDIATING", "VERIFYING", "ESCALATED")
RESOLVED_LIFECYCLE_STATUSES = ("RESOLVED", "CLOSED")
EXCLUDED_TEST_SOURCES = ("MANUAL_TEST", "SIMULATED", "FIXTURE")

_SORT_COLUMNS = {
    "incident_id": Incident.incident_id,
    "started_at": Incident.started_at,
    "updated_at": Incident.updated_at,
    "severity": Incident.severity,
    "status": Incident.status,
    "source": Incident.source,
    "title": Incident.title,
}


class IncidentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, incident: Incident) -> Incident:
        self.db.add(incident)
        self.db.flush()
        return incident

    def get_by_id(self, incident_id: int) -> Incident | None:
        return self.db.get(Incident, incident_id)

    def get_by_key(self, incident_key: str) -> Incident | None:
        return self.db.scalar(select(Incident).where(Incident.incident_key == incident_key))

    def _build_filters(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        primary_service_id: int | None = None,
        source: str | None = None,
        run_id: str | None = None,
        q: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        critical_only: bool = False,
    ) -> list[Any]:
        filters: list[Any] = []
        if operational_only:
            filters.append(Incident.source.notin_(EXCLUDED_TEST_SOURCES))
            filters.append(or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")))
        if linked_approval_only:
            filters.append(Incident.incident_id.in_(select(RecoveryApproval.incident_id)))
        if critical_only:
            filters.append(Incident.severity == "CRITICAL")
        if status is not None and status != "ALL":
            if status == "ACTIVE":
                filters.append(Incident.status.in_(ACTIVE_LIFECYCLE_STATUSES))
            else:
                filters.append(Incident.status == status)
        if severity is not None and severity != "ALL":
            filters.append(Incident.severity == severity)
        if primary_service_id is not None:
            filters.append(Incident.primary_service_id == primary_service_id)
        if source is not None and source != "ALL":
            filters.append(Incident.source == source)
        if run_id is not None:
            filters.append(Incident.run_id == run_id)
        if start_utc is not None:
            naive_start = start_utc.replace(tzinfo=None) if start_utc.tzinfo else start_utc
            filters.append(Incident.started_at >= naive_start)
        if end_utc is not None:
            naive_end = end_utc.replace(tzinfo=None) if end_utc.tzinfo else end_utc
            filters.append(Incident.started_at <= naive_end)
        if q and q.strip():
            like = f"%{q.strip()}%"
            conds = [
                Incident.title.ilike(like),
                Incident.incident_key.ilike(like),
                Incident.description.ilike(like),
                Incident.correlation_window_key.ilike(like),
            ]
            if q.strip().lstrip("#").isdigit():
                conds.append(Incident.incident_id == int(q.strip().lstrip("#")))
            filters.append(or_(*conds))
        return filters

    def list_filtered(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        primary_service_id: int | None = None,
        source: str | None = None,
        run_id: str | None = None,
        q: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        critical_only: bool = False,
        sort_by: str = "started_at",
        sort_dir: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        stmt = select(Incident)
        count_stmt = select(func.count(Incident.incident_id))

        filters = self._build_filters(
            status=status,
            severity=severity,
            primary_service_id=primary_service_id,
            source=source,
            run_id=run_id,
            q=q,
            start_utc=start_utc,
            end_utc=end_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
            critical_only=critical_only,
        )
        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        col = _SORT_COLUMNS.get(sort_by, Incident.started_at)
        order_fn = asc if str(sort_dir).lower() == "asc" else desc
        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(order_fn(col), desc(Incident.incident_id)).limit(limit).offset(offset)
            ).all()
        )
        return items, total

    def batch_enrichment_maps(self, incident_ids: list[int]) -> tuple[dict[int, str], dict[int, int], dict[int, bool]]:
        """Batch-load service names, evidence counts, and RCA flags with zero N+1 queries."""
        svc_names = {
            sid: name
            for sid, name in self.db.query(Service.service_id, Service.name).all()
        }
        if not incident_ids:
            return svc_names, {}, {}

        ev_counts = {
            int(iid): int(cnt)
            for iid, cnt in self.db.query(EvidenceReference.incident_id, func.count(EvidenceReference.evidence_id))
            .filter(EvidenceReference.incident_id.in_(incident_ids))
            .group_by(EvidenceReference.incident_id)
            .all()
            if iid is not None
        }
        rca_ids = {
            int(iid)
            for (iid,) in self.db.query(RcaAnalysis.incident_id)
            .filter(RcaAnalysis.incident_id.in_(incident_ids))
            .distinct()
            .all()
            if iid is not None
        }
        return svc_names, ev_counts, {iid: (iid in rca_ids) for iid in incident_ids}

    def get_summary_aggregates(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        primary_service_id: int | None = None,
        source: str | None = None,
        q: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        critical_only: bool = False,
    ) -> dict[str, Any]:
        filters = self._build_filters(
            status=status,
            severity=severity,
            primary_service_id=primary_service_id,
            source=source,
            q=q,
            start_utc=start_utc,
            end_utc=end_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
            critical_only=critical_only,
        )
        base_q = self.db.query(Incident)
        if filters:
            base_q = base_q.filter(*filters)

        total = int(base_q.count())
        by_status = {
            str(k): int(v)
            for k, v in self.db.query(Incident.status, func.count(Incident.incident_id))
            .filter(*filters)
            .group_by(Incident.status)
            .all()
        }
        by_severity = {
            str(k): int(v)
            for k, v in self.db.query(Incident.severity, func.count(Incident.incident_id))
            .filter(*filters)
            .group_by(Incident.severity)
            .all()
        }
        by_source = {
            str(k): int(v)
            for k, v in self.db.query(Incident.source, func.count(Incident.incident_id))
            .filter(*filters)
            .group_by(Incident.source)
            .all()
        }
        svc_names = {sid: name for sid, name in self.db.query(Service.service_id, Service.name).all()}
        by_service = [
            {
                "service_id": sid,
                "service_name": svc_names.get(sid, "unassigned") if sid is not None else "unassigned",
                "count": int(cnt),
            }
            for sid, cnt in self.db.query(Incident.primary_service_id, func.count(Incident.incident_id))
            .filter(*filters)
            .group_by(Incident.primary_service_id)
            .order_by(desc(func.count(Incident.incident_id)))
            .all()
        ]

        # Lightweight fetch of timestamps for MTTR & trend buckets (only 3 columns)
        ts_rows = (
            self.db.query(Incident.started_at, Incident.resolved_at, Incident.status, Incident.severity)
            .filter(*filters)
            .order_by(Incident.started_at.asc())
            .all()
        )
        res_durations = [
            max(0.0, (resolved_at - started_at).total_seconds())
            for started_at, resolved_at, st, _ in ts_rows
            if started_at is not None and resolved_at is not None and st in RESOLVED_LIFECYCLE_STATUSES
        ]
        mttr_sec = round(sum(res_durations) / len(res_durations), 1) if res_durations else None

        open_count = sum(by_status.get(s, 0) for s in ACTIVE_LIFECYCLE_STATUSES)
        investigating_count = by_status.get("INVESTIGATING", 0)
        resolved_count = sum(by_status.get(s, 0) for s in RESOLVED_LIFECYCLE_STATUSES)
        critical_count = by_severity.get("CRITICAL", 0)

        # Hourly trend buckets across filtered rows
        trend_map: dict[str, dict[str, Any]] = {}
        for started_at, _, st, _ in ts_rows:
            if started_at is None:
                continue
            bucket = started_at.strftime("%Y-%m-%d %H:00")
            entry = trend_map.setdefault(bucket, {"bucket": bucket, "total": 0, "open": 0, "resolved": 0})
            entry["total"] += 1
            if st in RESOLVED_LIFECYCLE_STATUSES:
                entry["resolved"] += 1
            else:
                entry["open"] += 1

        # Resolution duration trend (for resolved rows only — never fabricated)
        res_trend = [
            {"ts": resolved_at.strftime("%m-%d %H:%M"), "duration_sec": round(max(0.0, (resolved_at - started_at).total_seconds()), 1)}
            for started_at, resolved_at, st, _ in ts_rows
            if started_at is not None and resolved_at is not None and st in RESOLVED_LIFECYCLE_STATUSES
        ]

        return {
            "total": total,
            "open": open_count,
            "critical": critical_count,
            "investigating": investigating_count,
            "resolved": resolved_count,
            "mttr_seconds": mttr_sec,
            "by_status": by_status,
            "by_severity": by_severity,
            "by_source": by_source,
            "by_service": by_service,
            "trend": list(trend_map.values())[-24:],
            "resolution_trend": res_trend[-20:],
            "open_vs_resolved": [
                {"name": "Open / Active", "value": open_count},
                {"name": "Resolved / Closed", "value": resolved_count},
            ],
        }
