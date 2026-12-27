from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
import threading
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from ..core.config import get_settings
from ..core.errors import AuraAppError
from ..core.security import Principal
from ..models.anomaly import Anomaly
from ..models.diagnostic import DiagnosticSession, ProbeExecution
from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.invariant import InvariantEvaluation
from ..models.remediation import RemediationAction
from ..models.root_cause_candidate import RcaAnalysis, RootCauseCandidate
from ..rca import IncidentAnalyzer, RankingEngine, RcaEngine, ServiceDependencyGraph
from ..repositories.rca_repository import RcaRepository
from ..repositories.service_repo import ServiceRepository
from ..schemas.rca import RcaAnalysisDto, RootCauseCandidateDto
from .audit_service import AuditService

_inflight_lock = threading.Lock()
_inflight_incidents: set[int] = set()


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _enrich_candidate_dto(cand: RootCauseCandidate, svc_names: dict[int, str]) -> RootCauseCandidateDto:
    dto = RootCauseCandidateDto.model_validate(cand)
    dto.service_name = svc_names.get(cand.service_id) if cand.service_id else None
    bd = cand.score_breakdown or {}
    hop = bd.get("hop_distance")
    dto.hop_distance = int(hop) if isinstance(hop, (int, float)) else None
    sup_len = len(cand.supporting_evidence_json or [])
    dep_comp = float(bd.get("dependency_component", 0.0) or 0.0)
    dto.is_dependency_only = sup_len == 0 and dep_comp > 0 and cand.cause_category != "UNKNOWN_CAUSE"
    if cand.probability is not None:
        dto.belief_provenance = str(bd.get("belief_provenance") or "EMPIRICALLY_CALIBRATED")
    else:
        dto.belief_provenance = "HEURISTIC_SCORE"
    return dto


def _build_grafana_rca_url(service_name: str | None, start_dt: datetime | None, end_dt: datetime | None) -> str:
    base = get_settings().grafana_url.rstrip("/")
    params: dict[str, Any] = {}
    if service_name:
        params["var-service"] = service_name
    if start_dt:
        s_utc = start_dt.replace(tzinfo=timezone.utc) if start_dt.tzinfo is None else start_dt
        params["from"] = int(s_utc.timestamp() * 1000)
    if end_dt:
        e_utc = end_dt.replace(tzinfo=timezone.utc) if end_dt.tzinfo is None else end_dt
        params["to"] = int(e_utc.timestamp() * 1000)
    qs = urlencode(params)
    return f"{base}/d/cinebook-app-obs/cinebook-application-observability" + (f"?{qs}" if qs else "")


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
        self.graph = graph or ServiceDependencyGraph()
        self.engine = RcaEngine(
            graph=self.graph,
            prometheus=prometheus,
            loki=loki,
            tempo=tempo,
            ranking_engine=RankingEngine(include_invariants=include_invariants),
        )

    def enrich_candidates(self, candidates: list[RootCauseCandidate]) -> list[RootCauseCandidateDto]:
        svc_names = self.repo.service_names_map()
        return [_enrich_candidate_dto(c, svc_names) for c in candidates]

    def get_summary(self, *, operational_only: bool = False, linked_approval_only: bool = False) -> dict[str, Any]:
        return self.repo.get_summary(operational_only=operational_only, linked_approval_only=linked_approval_only)

    def list_selector_incidents(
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
        return self.repo.list_incidents_for_selector(
            q=q,
            service_id=service_id,
            severity=severity,
            status=status,
            start_utc=start_utc,
            end_utc=end_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
            limit=limit,
            offset=offset,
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

    def get_incident_context_bundle(self, incident_id: int) -> dict[str, Any]:
        """Full investigation context for Module 05 RCA Dashboard (never triggers a new analysis)."""
        inc = self.db.get(Incident, incident_id)
        if inc is None:
            raise AuraAppError("NOT_FOUND", f"Incident {incident_id} not found.", status_code=404)

        svc_names = self.repo.service_names_map()
        primary_service = svc_names.get(inc.primary_service_id) if inc.primary_service_id else None

        analysis = self.repo.get_latest_for_incident(incident_id)
        candidates = self.repo.list_candidates_for_analysis(analysis.id) if analysis else []
        cand_dtos = [_enrich_candidate_dto(c, svc_names) for c in candidates]

        history_rows, history_total = self.repo.list_history(incident_id, limit=25, offset=0)

        # Persisted evidence items grouped by stance
        ev_rows = list(
            self.db.scalars(
                select(EvidenceReference)
                .where(EvidenceReference.incident_id == incident_id)
                .order_by(EvidenceReference.observed_at.desc())
                .limit(100)
            ).all()
        )
        evidence_items = []
        evidence_by_stance: dict[str, int] = {"SUPPORTING": 0, "CONTRADICTING": 0, "MISSING": 0, "NEUTRAL": 0}
        for e in ev_rows:
            st = str(e.stance or "NEUTRAL").upper()
            evidence_by_stance[st] = evidence_by_stance.get(st, 0) + 1
            obs = e.observed_at.replace(tzinfo=timezone.utc) if e.observed_at and e.observed_at.tzinfo is None else e.observed_at
            evidence_items.append(
                {
                    "evidence_id": e.evidence_id,
                    "service_name": svc_names.get(e.service_id) if e.service_id else None,
                    "source_type": e.source_type,
                    "stance": st,
                    "external_system": e.external_system,
                    "external_ref": e.external_ref,
                    "metric_name": e.metric_name,
                    "metric_value": float(e.metric_value) if e.metric_value is not None else None,
                    "trace_id": e.trace_id,
                    "summary_redacted": e.summary_redacted,
                    "data_quality_status": e.data_quality_status,
                    "observed_at": obs.isoformat() if obs else None,
                }
            )

        # Latest active diagnostic session & probe executions
        diag_row = self.db.scalar(
            select(DiagnosticSession)
            .where(DiagnosticSession.incident_id == incident_id)
            .order_by(desc(DiagnosticSession.started_at))
            .limit(1)
        )
        diagnostic_summary: dict[str, Any] | None = None
        if diag_row is not None:
            probes = list(
                self.db.scalars(
                    select(ProbeExecution)
                    .where(ProbeExecution.session_ref_id == diag_row.id)
                    .order_by(ProbeExecution.executed_at.asc(), ProbeExecution.execution_id.asc())
                ).all()
            )
            diagnostic_summary = {
                "session_id": diag_row.session_id,
                "rca_analysis_id": diag_row.rca_analysis_id,
                "strategy": diag_row.strategy,
                "status": diag_row.status,
                "belief_provenance": diag_row.belief_provenance,
                "initial_entropy_bits": float(diag_row.initial_entropy_bits),
                "final_entropy_bits": float(diag_row.final_entropy_bits),
                "entropy_reduction_bits": float(diag_row.entropy_reduction_bits),
                "probes_executed": diag_row.probes_executed,
                "total_cost": float(diag_row.total_cost_spent),
                "stopping_reason": diag_row.stopping_reason,
                "probes": [
                    {
                        "step_no": idx + 1,
                        "execution_id": p.execution_id,
                        "probe_code": p.probe_code,
                        "target_service": p.target_service,
                        "outcome_label": p.outcome_label,
                        "expected_ig_bits": float(p.expected_ig_bits) if p.expected_ig_bits is not None else None,
                        "entropy_before_bits": float(p.entropy_before_bits),
                        "observed_entropy_after_bits": float(p.entropy_after_bits),
                        "estimated_cost": float(p.estimated_cost),
                        "utility_score": float(p.utility_score) if p.utility_score is not None else None,
                        "duration_ms": float(p.duration_ms),
                    }
                    for idx, p in enumerate(probes)
                ],
            }

        # Behavioral invariants linked to this incident
        inv_rows = list(
            self.db.scalars(
                select(InvariantEvaluation)
                .where(InvariantEvaluation.incident_id == incident_id)
                .order_by(desc(InvariantEvaluation.evaluated_at))
                .limit(20)
            ).all()
        )
        invariants = [
            {
                "evaluation_id": r.evaluation_id,
                "invariant_code": r.invariant_code,
                "service_name": r.service_name,
                "status": r.status,
                "severity": r.severity,
                "data_quality": r.data_quality,
                "observed_summary": r.observed_summary,
                "explanation": r.explanation,
                "evaluated_at": (r.evaluated_at.replace(tzinfo=timezone.utc) if r.evaluated_at.tzinfo is None else r.evaluated_at).isoformat(),
            }
            for r in inv_rows
        ]

        # Remediation recommendations (SIMULATION_ONLY)
        rem_rows = list(
            self.db.scalars(
                select(RemediationAction)
                .where(RemediationAction.incident_id == incident_id)
                .order_by(desc(RemediationAction.created_at))
                .limit(10)
            ).all()
        )
        recommendations = [
            {
                "action_id": r.action_id,
                "recommendation_uid": r.recommendation_uid,
                "action_code": r.action_code,
                "target_service": r.target_service_name,
                "risk_level": r.risk_level,
                "status": r.status,
                "execution_mode": r.execution_mode,
                "policy_decision": r.policy_decision,
                "rationale": r.explanation,
            }
            for r in rem_rows
        ]

        started_utc = inc.started_at.replace(tzinfo=timezone.utc) if inc.started_at and inc.started_at.tzinfo is None else inc.started_at
        end_utc = (started_utc + timedelta(minutes=20)) if started_utc else datetime.now(timezone.utc)
        start_win = (started_utc - timedelta(minutes=15)) if started_utc else end_utc - timedelta(minutes=35)
        grafana_url = _build_grafana_rca_url(primary_service, start_win, end_utc)

        suspected_services = sorted(
            {
                c.service_name
                for c in cand_dtos
                if c.service_name and not c.is_dependency_only and len(c.supporting_evidence_json) > 0
            }
        )
        top_candidate = cand_dtos[0] if cand_dtos else None
        diagnosis_status = "UNANALYZED"
        if analysis:
            if analysis.analysis_status != "COMPLETED":
                diagnosis_status = analysis.analysis_status
            elif top_candidate and (top_candidate.is_tied or top_candidate.is_dependency_only or top_candidate.cause_category == "UNKNOWN_CAUSE"):
                diagnosis_status = "UNCERTAIN"
            else:
                diagnosis_status = "CORRELATED_LEAD"

        # Compute honest first abnormal observation timestamp (never conflated with exact failure start)
        earliest_anom_dt = self.db.scalar(
            select(Anomaly.detected_at)
            .where(Anomaly.incident_id == incident_id)
            .order_by(Anomaly.detected_at.asc())
            .limit(1)
        )
        earliest_ev_dt = min(
            (e.observed_at for e in ev_rows if e.observed_at is not None),
            default=None,
        )
        if earliest_anom_dt is not None:
            raw_first = earliest_anom_dt
            first_abnormal_source = "ANOMALY"
        elif earliest_ev_dt is not None:
            raw_first = earliest_ev_dt
            first_abnormal_source = "EVIDENCE"
        elif inc.started_at is not None:
            raw_first = inc.started_at
            first_abnormal_source = "INCIDENT_START"
        else:
            raw_first = None
            first_abnormal_source = None
        first_abnormal_utc = (
            raw_first.replace(tzinfo=timezone.utc)
            if raw_first is not None and raw_first.tzinfo is None
            else raw_first
        )

        # Distinct missing evidence requirement count across candidates (separate from collected evidence!)
        missing_req_keys: set[str] = set()
        for c in cand_dtos:
            for item in (c.missing_evidence_json or []):
                if isinstance(item, dict):
                    missing_req_keys.add(f"{item.get('evidence_type', '')}:{item.get('rule_id', '')}:{item.get('source_service', '')}")
                else:
                    missing_req_keys.add(str(item))

        return {
            "incident": {
                "incident_id": inc.incident_id,
                "incident_key": inc.incident_key,
                "title": inc.title,
                "source": inc.source,
                "severity": inc.severity,
                "status": inc.status,
                "primary_service_id": inc.primary_service_id,
                "service_name": primary_service,
                "started_at": started_utc.isoformat() if started_utc else None,
            },
            "first_abnormal_observed_at": first_abnormal_utc.isoformat() if first_abnormal_utc else None,
            "first_abnormal_source": first_abnormal_source,
            "missing_evidence_count": len(missing_req_keys),
            "diagnosis_status": diagnosis_status,
            "analysis": RcaAnalysisDto.model_validate(analysis).model_dump(mode="json") if analysis else None,
            "candidates": [c.model_dump(mode="json") for c in cand_dtos],
            "history": [RcaAnalysisDto.model_validate(h).model_dump(mode="json") for h in history_rows],
            "history_total": history_total,
            "evidence_items": evidence_items,
            "evidence_counts": evidence_by_stance,
            "diagnostic_summary": diagnostic_summary,
            "invariant_evaluations": invariants,
            "recommendations": recommendations,
            "dependency_graph": self.graph.snapshot(),
            "suspected_services": suspected_services,
            "grafana_url": grafana_url,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def compare_analyses(self, base_id: str, target_id: str) -> dict[str, Any]:
        base, base_cands = self.get_by_analysis_id(base_id)
        target, target_cands = self.get_by_analysis_id(target_id)
        svc_names = self.repo.service_names_map()

        base_map = {c.cause_code: _enrich_candidate_dto(c, svc_names) for c in base_cands}
        target_map = {c.cause_code: _enrich_candidate_dto(c, svc_names) for c in target_cands}
        all_codes = sorted(set(base_map.keys()) | set(target_map.keys()))

        diffs = []
        for code in all_codes:
            b = base_map.get(code)
            t = target_map.get(code)
            if b and t:
                rank_delta = b.rank_position - t.rank_position  # positive = moved up in rank
                score_delta = round(float(t.raw_score) - float(b.raw_score), 4)
                change = "MOVED_UP" if rank_delta > 0 else ("MOVED_DOWN" if rank_delta < 0 else ("SCORE_CHANGED" if score_delta != 0 else "UNCHANGED"))
            elif t and not b:
                rank_delta, score_delta, change = None, None, "ADDED"
            else:
                rank_delta, score_delta, change = None, None, "REMOVED"

            if change != "UNCHANGED" or (t and t.rank_position <= 5) or (b and b.rank_position <= 5):
                diffs.append(
                    {
                        "cause_code": code,
                        "service_name": (t or b).service_name if (t or b) else None,
                        "change": change,
                        "base_rank": b.rank_position if b else None,
                        "target_rank": t.rank_position if t else None,
                        "rank_delta": rank_delta,
                        "base_score": float(b.raw_score) if b else None,
                        "target_score": float(t.raw_score) if t else None,
                        "score_delta": score_delta,
                        "base_supporting": len(b.supporting_evidence_json) if b else 0,
                        "target_supporting": len(t.supporting_evidence_json) if t else 0,
                    }
                )

        diffs.sort(key=lambda d: (d["target_rank"] if d["target_rank"] is not None else 9999, d["cause_code"]))
        return {
            "base": RcaAnalysisDto.model_validate(base).model_dump(mode="json"),
            "target": RcaAnalysisDto.model_validate(target).model_dump(mode="json"),
            "diffs": diffs,
        }

    def export_analysis_report(self, analysis_id: str, *, fmt: str = "json") -> tuple[str, str]:
        analysis, candidates = self.get_by_analysis_id(analysis_id)
        cand_dtos = self.enrich_candidates(candidates)
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow([
                "analysis_id", "incident_id", "iteration_no", "ranking_version", "rank_position",
                "cause_code", "cause_category", "service_name", "raw_score", "belief_provenance",
                "probability", "evidence_coverage", "is_tied", "is_dependency_only",
                "supporting_count", "contradicting_count", "missing_count", "causal_status", "description",
            ])
            for c in cand_dtos:
                writer.writerow([
                    _csv_safe(analysis.analysis_id),
                    analysis.incident_id,
                    analysis.iteration_no,
                    _csv_safe(analysis.ranking_version),
                    c.rank_position,
                    _csv_safe(c.cause_code),
                    _csv_safe(c.cause_category),
                    _csv_safe(c.service_name),
                    str(c.raw_score),
                    _csv_safe(c.belief_provenance),
                    "" if c.probability is None else str(c.probability),
                    str(c.evidence_coverage),
                    c.is_tied,
                    c.is_dependency_only,
                    len(c.supporting_evidence_json),
                    len(c.contradicting_evidence_json),
                    len(c.missing_evidence_json),
                    _csv_safe(c.causal_status),
                    _csv_safe(c.description),
                ])
            return buf.getvalue(), "text/csv; charset=utf-8"

        import json
        payload = {
            "report_type": "AURA_OPS_RCA_REPORT",
            "mode": "SIMULATION_ONLY",
            "analysis": RcaAnalysisDto.model_validate(analysis).model_dump(mode="json"),
            "candidates": [c.model_dump(mode="json") for c in cand_dtos],
            "note": "Heuristic ranking scores are NOT calibrated probabilities; correlation does not prove causation.",
        }
        return json.dumps(payload, indent=2), "application/json; charset=utf-8"
