from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.remediation import RecoveryApproval
from ..models.root_cause_candidate import RootCauseCandidate
from ..models.service import Service
from .incident_repo import EXCLUDED_TEST_SOURCES


def _operational_incident_ids_subquery():
    return select(Incident.incident_id).where(
        Incident.source.notin_(EXCLUDED_TEST_SOURCES),
        or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")),
    )


class EvidenceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def service_names_map(self) -> dict[int, str]:
        return {int(r.service_id): str(r.name) for r in self.db.scalars(select(Service)).all()}

    def create(self, evidence: EvidenceReference) -> EvidenceReference:
        self.db.add(evidence)
        self.db.flush()
        return evidence

    def get_by_id(self, evidence_id: int) -> EvidenceReference | None:
        return self.db.get(EvidenceReference, evidence_id)

    def find_duplicate(self, *, incident_id: int | None, payload_hash: str) -> EvidenceReference | None:
        stmt = select(EvidenceReference).where(EvidenceReference.payload_hash == payload_hash)
        if incident_id is None:
            stmt = stmt.where(EvidenceReference.incident_id.is_(None))
        else:
            stmt = stmt.where(EvidenceReference.incident_id == incident_id)
        return self.db.scalar(stmt)

    def _build_filters(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        external_system: str | None = None,
        stance: str | None = None,
        data_quality_status: str | None = None,
        is_available: bool | None = None,
        trace_id: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
    ) -> list[Any]:
        filters: list[Any] = []
        if operational_only:
            op_inc_ids = _operational_incident_ids_subquery()
            filters.append(or_(EvidenceReference.incident_id.is_(None), EvidenceReference.incident_id.in_(op_inc_ids)))
        if linked_approval_only:
            filters.append(EvidenceReference.incident_id.in_(select(RecoveryApproval.incident_id)))
        if incident_id is not None:
            filters.append(EvidenceReference.incident_id == incident_id)
        if service_id is not None:
            filters.append(EvidenceReference.service_id == service_id)
        if source_type and source_type != "ALL":
            if source_type == "ADDITIONAL":
                filters.append(EvidenceReference.source_type.not_in(("METRIC", "LOG", "TRACE")))
            else:
                filters.append(EvidenceReference.source_type == source_type)
        if external_system and external_system != "ALL":
            filters.append(EvidenceReference.external_system == external_system)
        if stance and stance != "ALL":
            filters.append(EvidenceReference.stance == stance)
        if data_quality_status and data_quality_status != "ALL":
            filters.append(EvidenceReference.data_quality_status == data_quality_status)
        if is_available is not None:
            filters.append(EvidenceReference.is_available.is_(is_available))
        if trace_id and trace_id.strip():
            filters.append(EvidenceReference.trace_id == trace_id.strip())
        if from_utc is not None:
            filters.append(EvidenceReference.observed_at >= from_utc)
        if to_utc is not None:
            filters.append(EvidenceReference.observed_at <= to_utc)
        if q and q.strip():
            term = f"%{q.strip()}%"
            conds = [
                EvidenceReference.summary_redacted.ilike(term),
                EvidenceReference.metric_name.ilike(term),
                EvidenceReference.trace_id.ilike(term),
                EvidenceReference.external_ref.ilike(term),
            ]
            if q.strip().isdigit():
                conds.append(EvidenceReference.evidence_id == int(q.strip()))
            filters.append(or_(*conds))
        return filters

    def list_filtered(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        external_system: str | None = None,
        stance: str | None = None,
        data_quality_status: str | None = None,
        is_available: bool | None = None,
        trace_id: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        sort_by: str = "observed_at",
        sort_dir: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EvidenceReference], int]:
        filters = self._build_filters(
            incident_id=incident_id,
            service_id=service_id,
            source_type=source_type,
            external_system=external_system,
            stance=stance,
            data_quality_status=data_quality_status,
            is_available=is_available,
            trace_id=trace_id,
            q=q,
            from_utc=from_utc,
            to_utc=to_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
        )
        stmt = select(EvidenceReference)
        count_stmt = select(func.count(EvidenceReference.evidence_id))
        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = int(self.db.scalar(count_stmt) or 0)
        sort_col = {
            "observed_at": EvidenceReference.observed_at,
            "evidence_id": EvidenceReference.evidence_id,
            "source_type": EvidenceReference.source_type,
            "stance": EvidenceReference.stance,
            "data_quality_status": EvidenceReference.data_quality_status,
            "metric_value": EvidenceReference.metric_value,
        }.get(sort_by, EvidenceReference.observed_at)
        order = sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()

        items = list(
            self.db.scalars(
                stmt.order_by(order, EvidenceReference.evidence_id.desc()).limit(limit).offset(offset)
            ).all()
        )
        return items, total

    def get_summary(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        external_system: str | None = None,
        stance: str | None = None,
        data_quality_status: str | None = None,
        is_available: bool | None = None,
        trace_id: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
    ) -> dict[str, Any]:
        filters = self._build_filters(
            incident_id=incident_id,
            service_id=service_id,
            source_type=source_type,
            external_system=external_system,
            stance=stance,
            data_quality_status=data_quality_status,
            is_available=is_available,
            trace_id=trace_id,
            q=q,
            from_utc=from_utc,
            to_utc=to_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
        )
        svc_map = self.service_names_map()

        def _grouped(col: Any) -> dict[str, int]:
            st = select(col, func.count(EvidenceReference.evidence_id)).group_by(col)
            if filters:
                st = st.where(*filters)
            return {str(k or "UNKNOWN"): int(v) for k, v in self.db.execute(st).all()}

        agg_st = select(
            func.count(EvidenceReference.evidence_id),
            func.sum(case((EvidenceReference.is_available.is_(True), 1), else_=0)),
            func.sum(case((EvidenceReference.is_available.is_(False), 1), else_=0)),
            func.sum(
                case(
                    ((EvidenceReference.trace_id.is_not(None)) & (EvidenceReference.trace_id != ""), 1),
                    else_=0,
                )
            ),
        )
        if filters:
            agg_st = agg_st.where(*filters)
        agg_row = self.db.execute(agg_st).one()
        total = int(agg_row[0] or 0)
        available = int(agg_row[1] or 0)
        unavailable = int(agg_row[2] or 0)
        with_trace = int(agg_row[3] or 0)

        by_source = _grouped(EvidenceReference.source_type)
        by_stance = _grouped(EvidenceReference.stance)
        by_system = _grouped(EvidenceReference.external_system)
        by_quality = _grouped(EvidenceReference.data_quality_status)

        svc_st = select(EvidenceReference.service_id, func.count(EvidenceReference.evidence_id)).group_by(
            EvidenceReference.service_id
        )
        if filters:
            svc_st = svc_st.where(*filters)
        by_service = sorted(
            [
                {
                    "service_id": sid,
                    "service_name": svc_map.get(sid) if sid is not None else "unscoped",
                    "count": int(cnt),
                }
                for sid, cnt in self.db.execute(svc_st).all()
            ],
            key=lambda x: -x["count"],
        )

        # Hourly collection/observation timeline buckets computed portably in Python
        ts_st = select(EvidenceReference.observed_at)
        if filters:
            ts_st = ts_st.where(*filters)
        buckets: dict[str, int] = {}
        for (obs,) in self.db.execute(ts_st).all():
            if obs is None:
                continue
            dt = obs.replace(tzinfo=timezone.utc) if obs.tzinfo is None else obs.astimezone(timezone.utc)
            key = dt.strftime("%Y-%m-%d %H:00")
            buckets[key] = buckets.get(key, 0) + 1
        trend = [{"bucket": k, "count": v} for k, v in sorted(buckets.items())[-48:]]

        behavioral = by_source.get("INVARIANT", 0)
        operational = max(0, total - behavioral)

        # Missing evidence requirements live inside RCA candidates — kept strictly separate from collected evidence rows
        miss_st = select(RootCauseCandidate.missing_evidence_json)
        if operational_only:
            miss_st = miss_st.where(RootCauseCandidate.incident_id.in_(_operational_incident_ids_subquery()))
        if linked_approval_only:
            miss_st = miss_st.where(RootCauseCandidate.incident_id.in_(select(RecoveryApproval.incident_id)))
        if incident_id is not None:
            miss_st = miss_st.where(RootCauseCandidate.incident_id == incident_id)
        if service_id is not None:
            miss_st = miss_st.where(RootCauseCandidate.service_id == service_id)
        missing_requirements_count = 0
        for (miss_list,) in self.db.execute(miss_st).all():
            if isinstance(miss_list, list):
                missing_requirements_count += len(miss_list)

        metric_count = by_source.get("METRIC", 0)
        log_count = by_source.get("LOG", 0)
        trace_count = by_source.get("TRACE", 0)
        additional_count = max(0, total - (metric_count + log_count + trace_count))

        return {
            "total": total,
            "available_count": available,
            "unavailable_count": unavailable,
            "with_trace_id_count": with_trace,
            "metric_count": metric_count,
            "log_count": log_count,
            "trace_count": trace_count,
            "additional_count": additional_count,
            "invariant_count": behavioral,
            "probe_count": by_source.get("PROBE", 0),
            "supporting_count": by_stance.get("SUPPORTING", 0),
            "contradicting_count": by_stance.get("CONTRADICTING", 0),
            "missing_count": by_stance.get("MISSING", 0),
            "neutral_count": by_stance.get("NEUTRAL", 0),
            "missing_requirements_count": missing_requirements_count,
            "by_source_type": by_source,
            "by_stance": by_stance,
            "by_external_system": by_system,
            "by_quality": by_quality,
            "by_service": by_service,
            "trend": trend,
            "operational_vs_behavioral": [
                {"name": "Operational", "value": operational},
                {"name": "Behavioral", "value": behavioral},
            ],
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
