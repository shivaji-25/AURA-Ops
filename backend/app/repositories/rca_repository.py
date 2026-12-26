from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.root_cause_candidate import RcaAnalysis, RootCauseCandidate


class RcaRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def next_iteration_no(self, incident_id: int) -> int:
        current = self.db.scalar(
            select(func.max(RcaAnalysis.iteration_no)).where(RcaAnalysis.incident_id == incident_id)
        )
        return int(current or 0) + 1

    def create_analysis(self, analysis: RcaAnalysis) -> RcaAnalysis:
        self.db.add(analysis)
        self.db.flush()
        return analysis

    def create_candidates(self, items: list[RootCauseCandidate]) -> list[RootCauseCandidate]:
        self.db.add_all(items)
        self.db.flush()
        return items

    def get_analysis_by_id(self, analysis_id: str) -> RcaAnalysis | None:
        return self.db.scalar(select(RcaAnalysis).where(RcaAnalysis.analysis_id == analysis_id))

    def get_latest_for_incident(self, incident_id: int) -> RcaAnalysis | None:
        return self.db.scalar(
            select(RcaAnalysis)
            .where(RcaAnalysis.incident_id == incident_id)
            .order_by(RcaAnalysis.iteration_no.desc())
            .limit(1)
        )

    def list_history(self, incident_id: int, *, limit: int = 20, offset: int = 0) -> tuple[list[RcaAnalysis], int]:
        total = int(
            self.db.scalar(select(func.count(RcaAnalysis.id)).where(RcaAnalysis.incident_id == incident_id)) or 0
        )
        items = list(
            self.db.scalars(
                select(RcaAnalysis)
                .where(RcaAnalysis.incident_id == incident_id)
                .order_by(RcaAnalysis.iteration_no.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def list_candidates_for_analysis(self, analysis_ref_id: int) -> list[RootCauseCandidate]:
        return list(
            self.db.scalars(
                select(RootCauseCandidate)
                .where(RootCauseCandidate.analysis_ref_id == analysis_ref_id)
                .order_by(RootCauseCandidate.rank_position.asc(), RootCauseCandidate.candidate_id.asc())
            ).all()
        )
