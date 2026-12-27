from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models.anomaly import Anomaly
from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.remediation import RecoveryApproval
from ..models.root_cause_candidate import RcaAnalysis, RootCauseCandidate
from ..models.service import Service
from .incident_repo import EXCLUDED_TEST_SOURCES


class RcaRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def service_names_map(self) -> dict[int, str]:
        return {int(r.service_id): str(r.name) for r in self.db.scalars(select(Service)).all()}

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

    def get_summary(self, *, operational_only: bool = False, linked_approval_only: bool = False) -> dict[str, Any]:
        """Full-dataset SQL aggregates across all persisted RCA runs and candidates."""
        analysis_filters: list[Any] = []
        ev_filters: list[Any] = [EvidenceReference.is_available.is_(True)]
        cand_filters: list[Any] = []
        if operational_only or linked_approval_only:
            inc_q = select(Incident.incident_id)
            if operational_only:
                inc_q = inc_q.where(
                    Incident.source.notin_(EXCLUDED_TEST_SOURCES),
                    or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")),
                )
            if linked_approval_only:
                inc_q = inc_q.where(Incident.incident_id.in_(select(RecoveryApproval.incident_id)))
            analysis_filters.append(RcaAnalysis.incident_id.in_(inc_q))
            ev_filters.append(EvidenceReference.incident_id.in_(inc_q))
            cand_filters.append(
                RootCauseCandidate.analysis_ref_id.in_(
                    select(RcaAnalysis.id).where(RcaAnalysis.incident_id.in_(inc_q))
                )
            )

        total_analyses = int(self.db.scalar(select(func.count(RcaAnalysis.id)).where(*analysis_filters)) or 0)
        incidents_analyzed = int(
            self.db.scalar(select(func.count(func.distinct(RcaAnalysis.incident_id))).where(*analysis_filters)) or 0
        )

        by_status: dict[str, int] = {}
        for st, cnt in self.db.execute(
            select(RcaAnalysis.analysis_status, func.count(RcaAnalysis.id))
            .where(*analysis_filters)
            .group_by(RcaAnalysis.analysis_status)
        ).all():
            by_status[str(st)] = int(cnt)

        by_version: dict[str, int] = {}
        for ver, cnt in self.db.execute(
            select(RcaAnalysis.ranking_version, func.count(RcaAnalysis.id))
            .where(*analysis_filters)
            .group_by(RcaAnalysis.ranking_version)
        ).all():
            by_version[str(ver)] = int(cnt)

        durations: list[float] = []
        for (timings,) in self.db.execute(select(RcaAnalysis.timings_json).where(*analysis_filters)).all():
            if isinstance(timings, dict) and timings.get("total_ms") is not None:
                try:
                    durations.append(float(timings["total_ms"]))
                except (TypeError, ValueError):
                    pass
        avg_duration_ms = round(sum(durations) / len(durations), 2) if durations else None

        total_candidates = int(
            self.db.scalar(select(func.count(RootCauseCandidate.candidate_id)).where(*cand_filters)) or 0
        )
        tied_candidates = int(
            self.db.scalar(
                select(func.count(RootCauseCandidate.candidate_id)).where(
                    RootCauseCandidate.is_tied.is_(True), *cand_filters
                )
            )
            or 0
        )
        available_evidence = int(
            self.db.scalar(select(func.count(EvidenceReference.evidence_id)).where(*ev_filters)) or 0
        )

        # Latest run per incident — count incidents whose latest run is INSUFFICIENT_EVIDENCE or has top-1 tie
        completed = by_status.get("COMPLETED", 0)
        insufficient = by_status.get("INSUFFICIENT_EVIDENCE", 0)
        inconclusive = by_status.get("INCONCLUSIVE", 0) + insufficient

        return {
            "total_analyses": total_analyses,
            "incidents_analyzed": incidents_analyzed,
            "completed_analyses": completed,
            "inconclusive_analyses": inconclusive,
            "insufficient_evidence_analyses": insufficient,
            "avg_duration_ms": avg_duration_ms,
            "total_candidates": total_candidates,
            "tied_candidates": tied_candidates,
            "available_evidence_count": available_evidence,
            "by_status": by_status,
            "by_ranking_version": by_version,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def list_incidents_for_selector(
        self,
        *,
        q: str | None = None,
        service_id: int | None = None,
        severity: str | None = None,
        status: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated incident selector enriched without N+1 queries."""
        filters = []
        if operational_only:
            filters.append(Incident.source.notin_(EXCLUDED_TEST_SOURCES))
            filters.append(or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")))
        if linked_approval_only:
            filters.append(Incident.incident_id.in_(select(RecoveryApproval.incident_id)))
        if service_id is not None:
            filters.append(Incident.primary_service_id == service_id)
        if severity and severity != "ALL":
            filters.append(Incident.severity == severity)
        if status and status != "ALL":
            filters.append(Incident.status == status)
        if start_utc is not None:
            filters.append(Incident.started_at >= start_utc)
        if end_utc is not None:
            filters.append(Incident.started_at <= end_utc)
        if q and q.strip():
            term = f"%{q.strip()}%"
            conds = [Incident.title.ilike(term), Incident.incident_key.ilike(term)]
            if q.strip().isdigit():
                conds.append(Incident.incident_id == int(q.strip()))
            filters.append(or_(*conds))

        count_stmt = select(func.count(Incident.incident_id))
        list_stmt = select(Incident)
        for f in filters:
            count_stmt = count_stmt.where(f)
            list_stmt = list_stmt.where(f)

        total = int(self.db.scalar(count_stmt) or 0)
        inc_rows = list(
            self.db.scalars(
                list_stmt.order_by(Incident.started_at.desc(), Incident.incident_id.desc()).limit(limit).offset(offset)
            ).all()
        )
        if not inc_rows:
            return [], total

        inc_ids = [r.incident_id for r in inc_rows]
        svc_map = self.service_names_map()

        anom_counts = {
            int(iid): int(cnt)
            for iid, cnt in self.db.execute(
                select(Anomaly.incident_id, func.count(Anomaly.anomaly_id))
                .where(Anomaly.incident_id.in_(inc_ids))
                .group_by(Anomaly.incident_id)
            ).all()
            if iid is not None
        }
        ev_counts = {
            int(iid): int(cnt)
            for iid, cnt in self.db.execute(
                select(EvidenceReference.incident_id, func.count(EvidenceReference.evidence_id))
                .where(EvidenceReference.incident_id.in_(inc_ids))
                .group_by(EvidenceReference.incident_id)
            ).all()
            if iid is not None
        }

        # Latest RCA run per incident in a single grouped subquery
        latest_sub = (
            select(RcaAnalysis.incident_id, func.max(RcaAnalysis.iteration_no).label("max_iter"))
            .where(RcaAnalysis.incident_id.in_(inc_ids))
            .group_by(RcaAnalysis.incident_id)
            .subquery()
        )
        latest_rca_map: dict[int, RcaAnalysis] = {}
        for row in self.db.scalars(
            select(RcaAnalysis).join(
                latest_sub,
                (RcaAnalysis.incident_id == latest_sub.c.incident_id)
                & (RcaAnalysis.iteration_no == latest_sub.c.max_iter),
            )
        ).all():
            latest_rca_map[row.incident_id] = row

        items: list[dict[str, Any]] = []
        for inc in inc_rows:
            ra = latest_rca_map.get(inc.incident_id)
            started = inc.started_at.replace(tzinfo=timezone.utc) if inc.started_at and inc.started_at.tzinfo is None else inc.started_at
            analyzed_at = None
            if ra and ra.created_at:
                analyzed_at = (ra.created_at.replace(tzinfo=timezone.utc) if ra.created_at.tzinfo is None else ra.created_at).isoformat()
            items.append(
                {
                    "incident_id": inc.incident_id,
                    "incident_key": inc.incident_key,
                    "title": inc.title,
                    "primary_service_id": inc.primary_service_id,
                    "service_name": svc_map.get(inc.primary_service_id) if inc.primary_service_id else None,
                    "severity": inc.severity,
                    "status": inc.status,
                    "source": inc.source,
                    "started_at": started.isoformat() if started else None,
                    "anomaly_count": anom_counts.get(inc.incident_id, 0),
                    "evidence_count": ev_counts.get(inc.incident_id, 0),
                    "latest_analysis_id": ra.analysis_id if ra else None,
                    "latest_analysis_status": ra.analysis_status if ra else "NOT_ANALYZED",
                    "latest_iteration_no": ra.iteration_no if ra else None,
                    "latest_ranking_version": ra.ranking_version if ra else None,
                    "latest_analyzed_at": analyzed_at,
                }
            )
        return items, total
