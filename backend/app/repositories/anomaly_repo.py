from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.anomaly import Anomaly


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

    def list_filtered(
        self,
        *,
        service_id: int | None = None,
        incident_id: int | None = None,
        severity: str | None = None,
        detector_name: str | None = None,
        status: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Anomaly], int]:
        stmt = select(Anomaly)
        count_stmt = select(func.count(Anomaly.anomaly_id))
        filters = []
        if service_id is not None:
            filters.append(Anomaly.service_id == service_id)
        if incident_id is not None:
            filters.append(Anomaly.incident_id == incident_id)
        if severity is not None:
            filters.append(Anomaly.severity == severity)
        if detector_name is not None:
            filters.append(Anomaly.detector_name == detector_name)
        if status is not None:
            filters.append(Anomaly.status == status)
        if from_utc is not None:
            filters.append(Anomaly.detected_at >= from_utc)
        if to_utc is not None:
            filters.append(Anomaly.detected_at <= to_utc)

        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(Anomaly.detected_at.desc(), Anomaly.anomaly_id.desc()).limit(limit).offset(offset)
            ).all()
        )
        return items, total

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
