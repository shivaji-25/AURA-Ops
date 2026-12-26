from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from ..models.anomaly import Anomaly
from ..models.service import Service

_SORT_COLUMNS = {
    "anomaly_id": Anomaly.anomaly_id,
    "detected_at": Anomaly.detected_at,
    "severity": Anomaly.severity,
    "detector_name": Anomaly.detector_name,
    "metric_or_event_key": Anomaly.metric_or_event_key,
    "anomaly_score": Anomaly.anomaly_score,
    "observed_value": Anomaly.observed_value,
}


class AnomalyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, anomaly: Anomaly) -> Anomaly:
        self.db.add(anomaly)
        self.db.flush()
        return anomaly

    def get_by_id(self, anomaly_id: int) -> Anomaly | None:
        return self.db.get(Anomaly, anomaly_id)

    def find_recent_by_dedup_key(self, dedup_key: str, *, since_utc: datetime) -> Anomaly | None:
        stmt = (
            select(Anomaly)
            .where(Anomaly.dedup_key == dedup_key, Anomaly.detected_at >= since_utc)
            .order_by(Anomaly.detected_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def _build_filters(
        self,
        *,
        service_id: int | None = None,
        incident_id: int | None = None,
        severity: str | None = None,
        detector_name: str | None = None,
        signal_type: str | None = None,
        metric_or_event_key: str | None = None,
        has_incident: bool | None = None,
        status: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
    ) -> list[Any]:
        filters: list[Any] = []
        if service_id is not None:
            filters.append(Anomaly.service_id == service_id)
        if incident_id is not None:
            filters.append(Anomaly.incident_id == incident_id)
        if severity is not None and severity != "ALL":
            filters.append(Anomaly.severity == severity)
        if detector_name is not None and detector_name != "ALL":
            filters.append(Anomaly.detector_name == detector_name)
        if signal_type is not None and signal_type != "ALL":
            filters.append(Anomaly.signal_type == signal_type)
        if metric_or_event_key is not None and metric_or_event_key != "ALL":
            filters.append(Anomaly.metric_or_event_key == metric_or_event_key)
        if has_incident is True:
            filters.append(Anomaly.incident_id.is_not(None))
        elif has_incident is False:
            filters.append(Anomaly.incident_id.is_(None))
        if status is not None and status != "ALL":
            filters.append(Anomaly.status == status)
        if from_utc is not None:
            filters.append(Anomaly.detected_at >= from_utc)
        if to_utc is not None:
            filters.append(Anomaly.detected_at <= to_utc)
        if q and q.strip():
            like = f"%{q.strip()}%"
            conds = [
                Anomaly.metric_or_event_key.ilike(like),
                Anomaly.detector_name.ilike(like),
                Anomaly.explanation.ilike(like),
            ]
            if q.strip().lstrip("#").isdigit():
                conds.append(Anomaly.anomaly_id == int(q.strip().lstrip("#")))
            filters.append(or_(*conds))
        return filters

    def list_filtered(
        self,
        *,
        service_id: int | None = None,
        incident_id: int | None = None,
        severity: str | None = None,
        detector_name: str | None = None,
        signal_type: str | None = None,
        metric_or_event_key: str | None = None,
        has_incident: bool | None = None,
        status: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        sort_by: str = "detected_at",
        sort_dir: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Anomaly], int]:
        stmt = select(Anomaly)
        count_stmt = select(func.count(Anomaly.anomaly_id))
        filters = self._build_filters(
            service_id=service_id,
            incident_id=incident_id,
            severity=severity,
            detector_name=detector_name,
            signal_type=signal_type,
            metric_or_event_key=metric_or_event_key,
            has_incident=has_incident,
            status=status,
            q=q,
            from_utc=from_utc,
            to_utc=to_utc,
        )
        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        col = _SORT_COLUMNS.get(sort_by, Anomaly.detected_at)
        order_fn = asc if str(sort_dir).lower() == "asc" else desc
        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(order_fn(col), desc(Anomaly.anomaly_id)).limit(limit).offset(offset)
            ).all()
        )
        return items, total

    def service_names_map(self) -> dict[int, str]:
        return {sid: name for sid, name in self.db.query(Service.service_id, Service.name).all()}

    def get_summary(self) -> dict[str, object]:
        total = int(self.db.scalar(select(func.count(Anomaly.anomaly_id))) or 0)
        by_sev = dict(
            self.db.execute(select(Anomaly.severity, func.count(Anomaly.anomaly_id)).group_by(Anomaly.severity)).all()
        )
        by_det = dict(
            self.db.execute(
                select(Anomaly.detector_name, func.count(Anomaly.anomaly_id)).group_by(Anomaly.detector_name)
            ).all()
        )
        by_status = dict(
            self.db.execute(select(Anomaly.status, func.count(Anomaly.anomaly_id)).group_by(Anomaly.status)).all()
        )
        return {"total": total, "by_severity": by_sev, "by_detector": by_det, "by_status": by_status}

    def get_analytics(
        self,
        *,
        service_id: int | None = None,
        severity: str | None = None,
        detector_name: str | None = None,
        signal_type: str | None = None,
        metric_or_event_key: str | None = None,
        has_incident: bool | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
    ) -> dict[str, Any]:
        filters = self._build_filters(
            service_id=service_id,
            severity=severity,
            detector_name=detector_name,
            signal_type=signal_type,
            metric_or_event_key=metric_or_event_key,
            has_incident=has_incident,
            q=q,
            from_utc=from_utc,
            to_utc=to_utc,
        )
        base_q = self.db.query(Anomaly)
        if filters:
            base_q = base_q.filter(*filters)
        total = int(base_q.count())

        by_sev = {
            str(k): int(v)
            for k, v in self.db.query(Anomaly.severity, func.count(Anomaly.anomaly_id))
            .filter(*filters)
            .group_by(Anomaly.severity)
            .all()
        }
        by_det = {
            str(k): int(v)
            for k, v in self.db.query(Anomaly.detector_name, func.count(Anomaly.anomaly_id))
            .filter(*filters)
            .group_by(Anomaly.detector_name)
            .all()
        }
        by_sig = {
            str(k): int(v)
            for k, v in self.db.query(Anomaly.signal_type, func.count(Anomaly.anomaly_id))
            .filter(*filters)
            .group_by(Anomaly.signal_type)
            .all()
        }
        svc_names = self.service_names_map()
        by_service = [
            {
                "service_id": sid,
                "service_name": svc_names.get(sid, f"svc-{sid}"),
                "count": int(cnt),
            }
            for sid, cnt in self.db.query(Anomaly.service_id, func.count(Anomaly.anomaly_id))
            .filter(*filters)
            .group_by(Anomaly.service_id)
            .order_by(desc(func.count(Anomaly.anomaly_id)))
            .all()
        ]
        by_metric = [
            {"metric": str(m), "count": int(cnt)}
            for m, cnt in self.db.query(Anomaly.metric_or_event_key, func.count(Anomaly.anomaly_id))
            .filter(*filters)
            .group_by(Anomaly.metric_or_event_key)
            .order_by(desc(func.count(Anomaly.anomaly_id)))
            .limit(10)
            .all()
        ]
        linked_cnt = int(
            self.db.query(func.count(Anomaly.anomaly_id))
            .filter(*filters, Anomaly.incident_id.is_not(None))
            .scalar()
            or 0
        )
        behavioral_cnt = by_sig.get("BEHAVIORAL_ANOMALY", 0)
        operational_cnt = max(0, total - behavioral_cnt)

        # Hourly trend buckets (2-column fetch only)
        ts_rows = (
            self.db.query(Anomaly.detected_at, Anomaly.signal_type)
            .filter(*filters)
            .order_by(Anomaly.detected_at.asc())
            .all()
        )
        trend_map: dict[str, dict[str, Any]] = {}
        for dt, st in ts_rows:
            if dt is None:
                continue
            bucket = dt.strftime("%Y-%m-%d %H:00")
            entry = trend_map.setdefault(bucket, {"bucket": bucket, "total": 0, "operational": 0, "behavioral": 0})
            entry["total"] += 1
            if st == "BEHAVIORAL_ANOMALY":
                entry["behavioral"] += 1
            else:
                entry["operational"] += 1

        return {
            "total": total,
            "critical": by_sev.get("CRITICAL", 0),
            "high": by_sev.get("HIGH", 0),
            "medium": by_sev.get("MEDIUM", 0),
            "low": by_sev.get("LOW", 0),
            "affected_services": len(by_service),
            "linked_to_incidents": linked_cnt,
            "unlinked": max(0, total - linked_cnt),
            "behavioral_count": behavioral_cnt,
            "operational_count": operational_cnt,
            "by_severity": by_sev,
            "by_detector": by_det,
            "by_signal_type": by_sig,
            "by_service": by_service,
            "by_metric": by_metric,
            "trend": list(trend_map.values())[-24:],
            "signal_breakdown": [
                {"name": "Operational", "value": operational_cnt},
                {"name": "Behavioral", "value": behavioral_cnt},
            ],
            "incident_association": [
                {"name": "Linked", "value": linked_cnt},
                {"name": "Unlinked", "value": max(0, total - linked_cnt)},
            ],
        }
