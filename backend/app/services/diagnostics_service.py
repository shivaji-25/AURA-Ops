from __future__ import annotations

import threading
import time
import uuid
from dataclasses import asdict
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..database.base import utc_now_naive
from ..diagnostics import (
    DiagnosticCostEstimator,
    OutcomeLikelihoodModel,
    ProbeRegistry,
    ProbeSelector,
    ReadOnlyProbeExecutor,
    StoppingConfig,
    bayesian_belief_update,
    estimate_beliefs_from_scores,
    evaluate_stopping_policy,
    summarize_uncertainty,
)
from ..invariants import BusinessEvidenceCollector, suggest_behavioral_probes
from ..models.diagnostic import DiagnosticSession, ProbeExecution
from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.invariant import InvariantEvaluation
from ..models.root_cause_candidate import RcaAnalysis, RootCauseCandidate
from ..models.service import Service
from ..normalization import compute_payload_hash
from ..repositories.rca_repository import RcaRepository
from .audit_service import AuditService

_diag_lock = threading.Lock()
_diag_inflight: set[int] = set()


class DiagnosticsService:
    """Uncertainty-Guided Active Observability service (Phase 7 + Phase 12C behavioral probe wiring)."""

    def __init__(
        self,
        db: Session,
        *,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
        evidence_collector: BusinessEvidenceCollector | None = None,
    ) -> None:
        self.db = db
        self.rca_repo = RcaRepository(db)
        self.audit = AuditService(db)
        self.registry = ProbeRegistry.with_behavioral_probes()
        self.likelihood_model = OutcomeLikelihoodModel()
        self.cost_estimator = DiagnosticCostEstimator()
        self.evidence_collector = evidence_collector or BusinessEvidenceCollector(prometheus=prometheus)
        self.executor = ReadOnlyProbeExecutor(
            prometheus=prometheus,
            loki=loki,
            tempo=tempo,
            cost_estimator=self.cost_estimator,
            evidence_collector=self.evidence_collector,
        )
        self.prometheus = prometheus
        self.loki = loki
        self.tempo = tempo

    def _available_sources(self) -> set[str]:
        from ..core.config import get_settings

        avail: set[str] = set()
        if self.prometheus.health_check():
            avail.add("PROMETHEUS")
            avail.add("HTTP_HEALTH")
        elif get_settings().health_native_probe_fallback:
            avail.add("HTTP_HEALTH")
        if self.loki.health_check():
            avail.add("LOKI")
        if self.tempo.health_check():
            avail.add("TEMPO")
        if self.evidence_collector is not None:
            avail.add("BEHAVIORAL_API")
        return avail

    def _behavioral_probe_hints(self, incident_id: int, target_service: str) -> list[dict[str, Any]]:
        rows = list(
            self.db.scalars(
                select(InvariantEvaluation)
                .where(
                    (InvariantEvaluation.incident_id == incident_id)
                    | (InvariantEvaluation.service_name == target_service)
                )
                .order_by(InvariantEvaluation.evaluated_at.desc())
                .limit(30)
            ).all()
        )
        latest: dict[str, str] = {}
        for r in rows:
            if r.invariant_code not in latest:
                latest[r.invariant_code] = r.status
        missing_codes = sorted(code for code, st in latest.items() if st == "INSUFFICIENT_EVIDENCE")
        return [asdict(h) for h in suggest_behavioral_probes(missing_codes)]

    def _load_incident_beliefs(self, incident_id: int, *, temperature: float = 1.0):
        inc = self.db.get(Incident, incident_id)
        if inc is None:
            raise AuraAppError("NOT_FOUND", f"Incident {incident_id} not found.", status_code=404)
        analysis = self.rca_repo.get_latest_for_incident(incident_id)
        if analysis is None:
            raise AuraAppError(
                "NOT_FOUND",
                f"No RCA analysis exists for incident {incident_id}; run POST /api/v1/rca/analyze/{incident_id} first.",
                status_code=404,
            )
        candidates = self.rca_repo.list_candidates_for_analysis(analysis.id)
        scores = {c.cause_code: float(c.raw_score) for c in candidates}
        avg_cov = sum(float(c.evidence_coverage) for c in candidates) / len(candidates) if candidates else 0.0
        target_svc = "api-gateway"
        if inc.primary_service_id is not None:
            svc = self.db.get(Service, inc.primary_service_id)
            if svc is not None:
                target_svc = svc.name
        dist = estimate_beliefs_from_scores(scores, method="softmax", temperature=temperature)
        unc = summarize_uncertainty(dist.beliefs, evidence_coverage=avg_cov)
        return inc, analysis, target_svc, dist, unc

    def get_uncertainty(self, incident_id: int, *, temperature: float = 1.0) -> dict[str, Any]:
        _, analysis, target_svc, dist, unc = self._load_incident_beliefs(incident_id, temperature=temperature)
        return {
            "incident_id": incident_id,
            "rca_analysis_id": analysis.analysis_id,
            "target_service": target_svc,
            "belief_provenance": dist.provenance.value,
            "belief_method": dist.method,
            "temperature": dist.temperature,
            "beliefs": {k: round(v, 6) for k, v in sorted(dist.beliefs.items(), key=lambda x: (-x[1], x[0]))},
            "uncertainty": asdict(unc),
            "behavioral_probe_hints": self._behavioral_probe_hints(incident_id, target_svc),
            "note": "Cold-start heuristic/prior beliefs — NOT experimentally calibrated probabilities.",
        }

    def get_utilities(
        self,
        incident_id: int,
        *,
        actor_role: str = "OPERATOR",
        budget_remaining: float = 10.0,
        min_information_gain: float = 0.01,
        temperature: float = 1.0,
    ) -> dict[str, Any]:
        _, analysis, target_svc, dist, unc = self._load_incident_beliefs(incident_id, temperature=temperature)
        selector = ProbeSelector(
            registry=self.registry,
            likelihood_model=self.likelihood_model,
            cost_estimator=self.cost_estimator,
            min_information_gain=min_information_gain,
        )
        decision = selector.select_next(
            prior_beliefs=dist.beliefs,
            target_service=target_svc,
            actor_role=actor_role,
            budget_remaining=budget_remaining,
            available_sources=self._available_sources(),
        )
        return {
            "incident_id": incident_id,
            "rca_analysis_id": analysis.analysis_id,
            "target_service": target_svc,
            "entropy_bits": unc.entropy_bits,
            "normalized_entropy": unc.normalized_entropy,
            "likelihood_provenance": self.likelihood_model.provenance,
            "likelihood_version": self.likelihood_model.version,
            "cost_version": self.cost_estimator.version,
            "selection_status": decision.status,
            "selected_probe_code": decision.selected_probe_code,
            "probes": [asdict(r) for r in decision.candidates],
            "behavioral_probe_hints": self._behavioral_probe_hints(incident_id, target_svc),
        }

    def run_session(
        self,
        incident_id: int,
        *,
        strategy: str = "IG_OVER_COST",
        max_probes: int = 3,
        max_cost_budget: float = 6.0,
        min_information_gain: float = 0.01,
        temperature: float = 1.0,
        random_seed: int = 42,
        principal: Principal,
    ) -> tuple[DiagnosticSession, list[ProbeExecution]]:
        with _diag_lock:
            if incident_id in _diag_inflight:
                raise AuraAppError("CONFLICT", f"Active diagnostic session already running for incident {incident_id}.", status_code=409)
            _diag_inflight.add(incident_id)

        try:
            inc, analysis, target_svc, init_dist, init_unc = self._load_incident_beliefs(incident_id, temperature=temperature)
            cfg = StoppingConfig(
                max_probes=max_probes,
                max_cost_budget=max_cost_budget,
                min_information_gain=min_information_gain,
            )
            selector = ProbeSelector(
                registry=self.registry,
                likelihood_model=self.likelihood_model,
                cost_estimator=self.cost_estimator,
                min_information_gain=min_information_gain,
            )

            session_id = f"DIAG-{uuid.uuid4().hex[:12].upper()}"
            avail_sources = self._available_sources()
            cur_beliefs = dict(init_dist.beliefs)
            cur_unc = init_unc
            executed_codes: set[str] = set()
            cost_spent = 0.0
            t_start = time.perf_counter()
            stopping_reason: str | None = None

            exec_records: list[ProbeExecution] = []
            session = DiagnosticSession(
                session_id=session_id,
                incident_id=incident_id,
                rca_analysis_id=analysis.analysis_id,
                strategy=strategy,
                status="RUNNING",
                belief_provenance=init_dist.provenance.value,
                initial_entropy_bits=Decimal(str(round(init_unc.entropy_bits, 6))),
                final_entropy_bits=Decimal(str(round(init_unc.entropy_bits, 6))),
                entropy_reduction_bits=Decimal("0"),
                probes_executed=0,
                total_cost_spent=Decimal("0"),
                initial_beliefs_json={k: round(v, 6) for k, v in cur_beliefs.items()},
                final_beliefs_json={k: round(v, 6) for k, v in cur_beliefs.items()},
                created_by=principal.subject,
            )
            self.db.add(session)
            self.db.flush()

            while True:
                elapsed = time.perf_counter() - t_start
                stop_pre = evaluate_stopping_policy(
                    cfg,
                    normalized_entropy=cur_unc.normalized_entropy,
                    top_belief=cur_unc.top_belief,
                    probes_executed=len(executed_codes),
                    cost_spent=cost_spent,
                    elapsed_sec=elapsed,
                    candidate_count=cur_unc.candidate_count,
                )
                if stop_pre.should_stop:
                    stopping_reason = stop_pre.reason
                    break

                decision = selector.select_next(
                    prior_beliefs=cur_beliefs,
                    target_service=target_svc,
                    strategy=strategy,
                    random_seed=random_seed + len(executed_codes),
                    actor_role=principal.role.value,
                    budget_remaining=max(0.0, max_cost_budget - cost_spent),
                    already_executed_codes=executed_codes,
                    available_sources=avail_sources,
                    remaining_time_sec=max(0.0, cfg.max_elapsed_sec - elapsed),
                )
                if decision.status != "SELECTED" or decision.selected_probe_code is None:
                    stopping_reason = "MIN_INFORMATION_GAIN_NOT_MET" if decision.status == "NO_INFORMATIVE_PROBE" else "NO_ELIGIBLE_PROBE"
                    break

                probe = self.registry.get(decision.selected_probe_code)
                if probe is None:
                    stopping_reason = "NO_ELIGIBLE_PROBE"
                    break

                chosen_meta = next((r for r in decision.candidates if r.probe_code == probe.probe_code), None)
                h_before = cur_unc.entropy_bits
                outcome = self.executor.execute(probe, target_service=target_svc)
                executed_codes.add(probe.probe_code)
                cost_spent += outcome.measured_cost

                # Bayesian update (no double-counting prior evidence)
                upd = bayesian_belief_update(cur_beliefs, probe.probe_code, outcome.outcome_label.value, self.likelihood_model)
                cur_beliefs = upd.posterior_beliefs
                cur_unc = summarize_uncertainty(cur_beliefs, evidence_coverage=init_unc.evidence_coverage)

                # Persist compact redacted evidence reference
                ev_hash = compute_payload_hash(
                    {"sess": session_id, "probe": probe.probe_code, "svc": target_svc, "out": outcome.outcome_label.value}
                )
                ev = EvidenceReference(
                    incident_id=incident_id,
                    service_id=inc.primary_service_id,
                    source_type="PROBE",
                    stance="SUPPORTING" if outcome.outcome_label.value in ("ELEVATED", "CRITICAL") else "CONTRADICTING",
                    external_system=(
                        "PROMETHEUS" if probe.adapter_type in ("PROMETHEUS", "HTTP_HEALTH") else probe.adapter_type
                    ),
                    external_ref=outcome.external_ref,
                    payload_hash=ev_hash,
                    summary_redacted=redact_text(outcome.summary_redacted, 1000),
                    severity="HIGH" if outcome.outcome_label.value == "CRITICAL" else ("MEDIUM" if outcome.outcome_label.value == "ELEVATED" else "LOW"),
                    data_quality_status="VALID" if outcome.exec_status.value == "SUCCESS" else "UNAVAILABLE",
                    is_available=outcome.exec_status.value == "SUCCESS",
                    observed_at=outcome.observed_at.replace(tzinfo=None),
                )
                self.db.add(ev)
                self.db.flush()

                pe = ProbeExecution(
                    session_ref_id=session.id,
                    incident_id=incident_id,
                    evidence_id=ev.evidence_id,
                    idempotency_key=f"{session_id}:{probe.probe_code}",
                    probe_code=probe.probe_code,
                    target_service=target_svc,
                    selection_policy=strategy,
                    expected_ig_bits=Decimal(str(round(chosen_meta.expected_information_gain, 6))) if (chosen_meta and chosen_meta.expected_information_gain is not None) else None,
                    estimated_cost=Decimal(str(round(probe.estimated_cost, 4))),
                    measured_cost=Decimal(str(round(outcome.measured_cost, 4))),
                    utility_score=Decimal(str(round(chosen_meta.utility, 6))) if (chosen_meta and chosen_meta.utility is not None) else None,
                    entropy_before_bits=Decimal(str(round(h_before, 6))),
                    entropy_after_bits=Decimal(str(round(cur_unc.entropy_bits, 6))),
                    outcome_label=outcome.outcome_label.value,
                    exec_status=outcome.exec_status.value,
                    duration_ms=Decimal(str(round(outcome.latency_ms, 2))),
                    volume_bytes=outcome.volume_bytes,
                    summary_redacted=outcome.summary_redacted,
                    alternatives_json=[asdict(r) for r in decision.candidates],
                    likelihood_version=self.likelihood_model.version,
                    cost_version=self.cost_estimator.version,
                    executed_by=principal.subject,
                )
                self.db.add(pe)
                self.db.flush()
                exec_records.append(pe)

            session.status = "COMPLETED"
            session.stopping_reason = stopping_reason or "STOPPED"
            session.final_entropy_bits = Decimal(str(round(cur_unc.entropy_bits, 6)))
            session.entropy_reduction_bits = Decimal(str(round(init_unc.entropy_bits - cur_unc.entropy_bits, 6)))
            session.probes_executed = len(exec_records)
            session.total_cost_spent = Decimal(str(round(cost_spent, 4)))
            session.final_beliefs_json = {k: round(v, 6) for k, v in cur_beliefs.items()}
            session.finished_at = utc_now_naive()

            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="DIAGNOSTIC_SESSION_COMPLETED",
                entity_type="diagnostic_session",
                entity_id=session.session_id,
                incident_id=incident_id,
                metadata={
                    "strategy": strategy,
                    "probes_executed": len(exec_records),
                    "stopping_reason": session.stopping_reason,
                    "entropy_reduction_bits": float(session.entropy_reduction_bits),
                },
            )
            self.db.commit()
            return session, exec_records
        finally:
            with _diag_lock:
                _diag_inflight.discard(incident_id)

    def get_session(self, session_id: str) -> tuple[DiagnosticSession, list[ProbeExecution]]:
        sess = self.db.scalar(select(DiagnosticSession).where(DiagnosticSession.session_id == session_id))
        if sess is None:
            raise AuraAppError("NOT_FOUND", f"Diagnostic session '{session_id}' not found.", status_code=404)
        execs = list(
            self.db.scalars(
                select(ProbeExecution).where(ProbeExecution.session_ref_id == sess.id).order_by(ProbeExecution.execution_id.asc())
            ).all()
        )
        return sess, execs

    def list_history(self, incident_id: int) -> list[DiagnosticSession]:
        return list(
            self.db.scalars(
                select(DiagnosticSession)
                .where(DiagnosticSession.incident_id == incident_id)
                .order_by(DiagnosticSession.started_at.desc())
            ).all()
        )
