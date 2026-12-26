from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models.evidence import EvidenceReference
from ..models.service import Service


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
    ) -> list[Any]:
        filters: list[Any] = []
        if incident_id is not None:
            filters.append(EvidenceReference.incident_id == incident_id)
        if service_id is not None:
            filters.append(EvidenceReference.service_id == service_id)
        if source_type and source_type != "ALL":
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
        )
        svc_map = self.service_names_map()

        def _grouped(col: Any) -> dict[str, int]:
            st = select(col, func.count(EvidenceReference.evidence_id)).group_by(col)
            if filters:
                st = st.where(*filters)
            return {str(k or "UNKNOWN"): int(v) for k, v in self.db.execute(st).all()}

        total_st = select(func.count(EvidenceReference.evidence_id))
        avail_st = select(func.count(EvidenceReference.evidence_id)).where(EvidenceReference.is_available.is_(True))
        unavail_st = select(func.count(EvidenceReference.evidence_id)).where(EvidenceReference.is_available.is_(False))
        trace_st = select(func.count(EvidenceReference.evidence_id)).where(
            EvidenceReference.trace_id.is_not(None), EvidenceReference.trace_id != ""
        )
        if filters:
            total_st = total_st.where(*filters)
            avail_st = avail_st.where(*filters)
            unavail_st = unavail_st.where(*filters)
            trace_st = trace_st.where(*filters)

        total = int(self.db.scalar(total_st) or 0)
        available = int(self.db.scalar(avail_st) or 0)
        unavailable = int(self.db.scalar(unavail_st) or 0)
        with_trace = int(self.db.scalar(trace_st) or 0)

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

        return {
            "total": total,
            "available_count": available,
            "unavailable_count": unavailable,
            "with_trace_id_count": with_trace,
            "metric_count": by_source.get("METRIC", 0),
            "log_count": by_source.get("LOG", 0),
            "trace_count": by_source.get("TRACE", 0),
            "invariant_count": behavioral,
            "probe_count": by_source.get("PROBE", 0),
            "supporting_count": by_stance.get("SUPPORTING", 0),
            "contradicting_count": by_stance.get("CONTRADICTING", 0),
            "missing_count": by_stance.get("MISSING", 0),
            "neutral_count": by_stance.get("NEUTRAL", 0),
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
