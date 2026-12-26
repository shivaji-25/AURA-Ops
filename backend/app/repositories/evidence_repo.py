from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.evidence import EvidenceReference


class EvidenceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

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

    def list_filtered(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        stance: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EvidenceReference], int]:
        stmt = select(EvidenceReference)
        count_stmt = select(func.count(EvidenceReference.evidence_id))

        filters = []
        if incident_id is not None:
            filters.append(EvidenceReference.incident_id == incident_id)
        if service_id is not None:
            filters.append(EvidenceReference.service_id == service_id)
        if source_type is not None:
            filters.append(EvidenceReference.source_type == source_type)
        if stance is not None:
            filters.append(EvidenceReference.stance == stance)
        if from_utc is not None:
            filters.append(EvidenceReference.observed_at >= from_utc)
        if to_utc is not None:
            filters.append(EvidenceReference.observed_at <= to_utc)

        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(EvidenceReference.observed_at.desc(), EvidenceReference.evidence_id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total
