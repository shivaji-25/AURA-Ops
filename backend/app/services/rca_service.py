from __future__ import annotations

import threading
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from ..core.errors import AuraAppError
from ..core.security import Principal
from ..models.incident import Incident
from ..models.root_cause_candidate import RcaAnalysis, RootCauseCandidate
from ..rca import IncidentAnalyzer, RankingEngine, RcaEngine, ServiceDependencyGraph
from ..repositories.rca_repository import RcaRepository
from ..repositories.service_repo import ServiceRepository
from .audit_service import AuditService

_inflight_lock = threading.Lock()
_inflight_incidents: set[int] = set()


class RcaService:
    """Versioned, concurrency-guarded RCA execution and retrieval service."""

    def __init__(
        self,
        db: Session,
        *,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
        graph: ServiceDependencyGraph | None = None,
        include_invariants: bool = True,
    ) -> None:
        self.db = db
        self.repo = RcaRepository(db)
        self.service_repo = ServiceRepository(db)
        self.incident_analyzer = IncidentAnalyzer(db)
        self.audit = AuditService(db)
        self.engine = RcaEngine(
            graph=graph,
            prometheus=prometheus,
            loki=loki,
            tempo=tempo,
            ranking_engine=RankingEngine(include_invariants=include_invariants),
        )

    def run_analysis(
        self,
        incident_id: int,
        *,
        pre_minutes: int = 15,
        incident_minutes: int = 15,
        post_minutes: int = 5,
        mode: str = "ONLINE",
        max_hops: int = 2,
        principal: Principal,
    ) -> tuple[RcaAnalysis, list[RootCauseCandidate]]:
        # Prevent duplicate concurrent RCA executions for the same incident
        with _inflight_lock:
            if incident_id in _inflight_incidents:
                raise AuraAppError(
                    "CONFLICT",
                    f"RCA analysis already running for incident {incident_id}.",
                    status_code=409,
                )
            _inflight_incidents.add(incident_id)

        try:
            # 1. Load context and execute external telemetry requests OUTSIDE any DB write lock!
            context = self.incident_analyzer.build_context(incident_id)
            output = self.engine.analyze(
                context,
                pre_minutes=pre_minutes,
                incident_minutes=incident_minutes,
                post_minutes=post_minutes,
                mode=mode,
                max_hops=max_hops,
            )

            # 2. Short cross-process serialized write transaction using SELECT ... FOR UPDATE on parent incident row
            # plus bounded retry on IntegrityError (resolves cross-process uk_rca_incident_iter races cleanly!).
            max_attempts = 4
            svc_ids = {s.name: s.service_id for s in self.service_repo.list_all()}
            for attempt in range(max_attempts):
                try:
                    # Serialize concurrent iteration allocation per incident across OS processes (MySQL row lock; no-op on SQLite)
                    self.db.execute(
                        select(Incident.incident_id).where(Incident.incident_id == incident_id).with_for_update()
                    )
                    iter_no = self.repo.next_iteration_no(incident_id)
                    analysis = self.repo.create_analysis(
                        RcaAnalysis(
                            analysis_id=output.analysis_id,
                            incident_id=incident_id,
                            iteration_no=iter_no,
                            analysis_status=output.analysis_status,
                            graph_version=output.graph_version,
                            ranking_version=output.ranking_version,
                            explanation_json=output.explanation,
                            timings_json=output.timings_ms,
                            created_by=principal.subject,
                        )
                    )

                    rows: list[RootCauseCandidate] = []
                    for rc in output.ranked_candidates:
                        rows.append(
                            RootCauseCandidate(
                                analysis_ref_id=analysis.id,
                                incident_id=incident_id,
                                service_id=svc_ids.get(rc.service_name),
                                cause_code=rc.candidate_code,
                                cause_category=rc.cause_category,
                                description=rc.description[:255],
                                rank_position=rc.rank_position,
                                raw_score=Decimal(str(round(rc.raw_score, 4))),
                                probability=None,  # Updated explicitly by Phase 7 diagnostics belief estimator
                                evidence_coverage=Decimal(str(round(rc.evidence_coverage, 4))),
                                causal_status="CORRELATED",
                                is_symptom_location=rc.is_symptom_location,
                                is_tied=rc.is_tied,
                                score_breakdown=rc.score_breakdown,
                                supporting_evidence_json=rc.supporting_evidence,
                                contradicting_evidence_json=rc.contradicting_evidence,
                                missing_evidence_json=rc.missing_evidence,
                                unresolved_questions_json=rc.unresolved_questions,
                                iteration_no=iter_no,
                            )
                        )
                    saved = self.repo.create_candidates(rows)

                    self.audit.record(
                        actor_id=principal.subject,
                        actor_role=principal.role.value,
                        event_type="RCA_ANALYZED",
                        entity_type="rca_analysis",
                        entity_id=analysis.analysis_id,
                        incident_id=incident_id,
                        metadata={
                            "iteration_no": iter_no,
                            "status": analysis.analysis_status,
                            "candidate_count": len(saved),
                            "total_ms": output.timings_ms.get("total_ms"),
                        },
                    )
                    self.db.commit()
                    return analysis, saved
                except IntegrityError as exc:
                    self.db.rollback()
                    if attempt == max_attempts - 1:
                        raise AuraAppError(
                            "CONFLICT",
                            f"Concurrent RCA iteration allocation conflict for incident {incident_id}; retry request.",
                            status_code=409,
                        ) from exc
            raise AuraAppError("CONFLICT", "Exhausted RCA iteration retry attempts.", status_code=409)
        finally:
            with _inflight_lock:
                _inflight_incidents.discard(incident_id)

    def get_latest(self, incident_id: int) -> tuple[RcaAnalysis, list[RootCauseCandidate]]:
        analysis = self.repo.get_latest_for_incident(incident_id)
        if analysis is None:
            raise AuraAppError("NOT_FOUND", f"No RCA analysis found for incident {incident_id}.", status_code=404)
        return analysis, self.repo.list_candidates_for_analysis(analysis.id)

    def get_by_analysis_id(self, analysis_id: str) -> tuple[RcaAnalysis, list[RootCauseCandidate]]:
        analysis = self.repo.get_analysis_by_id(analysis_id)
        if analysis is None:
            raise AuraAppError("NOT_FOUND", f"RCA analysis '{analysis_id}' not found.", status_code=404)
        return analysis, self.repo.list_candidates_for_analysis(analysis.id)

    def list_history(self, incident_id: int, *, limit: int = 20, offset: int = 0) -> tuple[list[RcaAnalysis], int]:
        return self.repo.list_history(incident_id, limit=limit, offset=offset)
