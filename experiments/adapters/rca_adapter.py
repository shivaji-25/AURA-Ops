from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from backend.app.rca import IncidentContext, RankingEngine, RcaAnalysisOutput, RcaEngine, ServiceDependencyGraph
from experiments.adapters.telemetry_adapter import AdapterBundle
from experiments.config.phase12d_schema import ExperimentScenarioInput


@dataclass(frozen=True)
class RcaAdapterOutput:
    v1_1_output: RcaAnalysisOutput
    v1_0_output: RcaAnalysisOutput
    predicted_root_cause: str | None
    predicted_service: str | None
    top_evidence_coverage: float
    ranked_candidates_compact: list[dict[str, Any]]
    tied_candidates: list[str]
    is_unknown_cause: bool
    latency_ms: float
    evidence_refs: list[str]


def build_incident_context_from_input(
    scenario_input: ExperimentScenarioInput,
    *,
    incident_id: int,
    anomalies_for_rca: list[dict[str, Any]],
    invariant_eval_dicts: list[dict[str, Any]],
    detector_disagreements: list[str],
    existing_evidence: list[dict[str, Any]] | None = None,
) -> IncidentContext:
    """Construct a real IncidentContext strictly without any ground-truth labels."""
    return IncidentContext(
        incident_id=incident_id,
        incident_key=f"EXP-{scenario_input.scenario_id}-{incident_id}",
        title=f"[{scenario_input.execution_mode.value}] {scenario_input.name}",
        source=scenario_input.incident_source,
        status="OPEN",
        severity=scenario_input.severity,
        primary_service_name=scenario_input.target_service,
        primary_service_id=None,
        affected_services=sorted(set(scenario_input.affected_services)),
        started_at=scenario_input.incident_started_at,
        anomalies=list(anomalies_for_rca),
        existing_evidence=list(existing_evidence or []),
        invariant_evaluations=list(invariant_eval_dicts),
        detector_disagreements=list(detector_disagreements),
    )


def run_genuine_rca(
    *,
    context: IncidentContext,
    adapters: AdapterBundle,
    graph: ServiceDependencyGraph | None = None,
    pre_minutes: int = 15,
    incident_minutes: int = 15,
    mode: str = "ONLINE",
    max_hops: int = 2,
) -> RcaAdapterOutput:
    """Execute the real unmodified RcaEngine for both ranker-v1.1 and ranker-v1.0.

    Receives NO ground-truth labels. Returns genuine ranked candidates, ties,
    UNKNOWN_CAUSE outcomes, and evidence references honestly.
    """
    t0 = time.perf_counter()
    shared_graph = graph or ServiceDependencyGraph()

    engine_v1_1 = RcaEngine(
        graph=shared_graph,
        prometheus=adapters.prometheus,
        loki=adapters.loki,
        tempo=adapters.tempo,
        ranking_engine=RankingEngine(include_invariants=True),
    )
    out_v1_1 = engine_v1_1.analyze(
        context,
        pre_minutes=pre_minutes,
        incident_minutes=incident_minutes,
        mode=mode,
        max_hops=max_hops,
    )

    # Run explicit ranker-v1.0 baseline (invariant-free) on identical adapters & context
    engine_v1_0 = RcaEngine(
        graph=shared_graph,
        prometheus=adapters.prometheus,
        loki=adapters.loki,
        tempo=adapters.tempo,
        ranking_engine=RankingEngine(include_invariants=False),
    )
    out_v1_0 = engine_v1_0.analyze(
        context,
        pre_minutes=pre_minutes,
        incident_minutes=incident_minutes,
        mode=mode,
        max_hops=max_hops,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    ranked = out_v1_1.ranked_candidates
    top = ranked[0] if ranked else None
    is_unknown = bool(top is None or top.cause_category == "UNKNOWN_CAUSE")
    pred_cause = top.cause_category if top is not None else None
    pred_svc = top.service_name if top is not None else None
    top_cov = float(top.evidence_coverage) if top is not None else 0.0

    refs: set[str] = set()
    compact: list[dict[str, Any]] = []
    tied_codes: list[str] = []
    for rc in ranked:
        if rc.is_tied:
            tied_codes.append(rc.candidate_code)
        for item in rc.supporting_evidence + rc.contradicting_evidence + rc.missing_evidence:
            if item.get("external_ref"):
                refs.add(str(item["external_ref"]))
        compact.append(
            {
                "rank_position": rc.rank_position,
                "candidate_code": rc.candidate_code,
                "cause_category": rc.cause_category,
                "service_name": rc.service_name,
                "raw_score": rc.raw_score,
                "evidence_coverage": rc.evidence_coverage,
                "is_tied": rc.is_tied,
                "supporting_count": rc.supporting_count,
                "contradicting_count": rc.contradicting_count,
                "missing_count": rc.missing_count,
            }
        )

    return RcaAdapterOutput(
        v1_1_output=out_v1_1,
        v1_0_output=out_v1_0,
        predicted_root_cause=pred_cause,
        predicted_service=pred_svc,
        top_evidence_coverage=top_cov,
        ranked_candidates_compact=compact,
        tied_candidates=tied_codes,
        is_unknown_cause=is_unknown,
        latency_ms=latency_ms,
        evidence_refs=sorted(refs),
    )
