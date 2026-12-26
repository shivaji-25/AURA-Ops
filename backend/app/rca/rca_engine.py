from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from .candidate_generator import CandidateGenerator
from .dependency_graph import ServiceDependencyGraph
from .evidence_evaluator import EvidenceEvaluator
from .explanation_generator import build_rca_explanation
from .incident_analyzer import IncidentContext
from .log_analyzer import LogEvidenceAnalyzer
from .metric_analyzer import MetricEvidenceAnalyzer
from .ranking_engine import RankedCandidate, RankingEngine
from .temporal_correlation import build_correlation_window
from .trace_analyzer import TraceEvidenceAnalyzer


@dataclass
class RcaAnalysisOutput:
    analysis_id: str
    analysis_status: str
    ranked_candidates: list[RankedCandidate]
    explanation: dict[str, Any]
    timings_ms: dict[str, float]
    graph_version: str
    ranking_version: str


class RcaEngine:
    """Modular, deterministic, evidence-supported RCA orchestrator (no active probes/remediation)."""

    def __init__(
        self,
        *,
        graph: ServiceDependencyGraph | None = None,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
        ranking_engine: RankingEngine | None = None,
    ) -> None:
        self.graph = graph or ServiceDependencyGraph()
        self.metric_analyzer = MetricEvidenceAnalyzer(prometheus)
        self.log_analyzer = LogEvidenceAnalyzer(loki)
        self.trace_analyzer = TraceEvidenceAnalyzer(tempo)
        self.candidate_generator = CandidateGenerator(self.graph)
        self.evaluator = EvidenceEvaluator()
        self.ranker = ranking_engine or RankingEngine()

    def analyze(
        self,
        context: IncidentContext,
        *,
        pre_minutes: int = 15,
        incident_minutes: int = 15,
        post_minutes: int = 5,
        mode: str = "ONLINE",
        max_hops: int = 2,
    ) -> RcaAnalysisOutput:
        t_start = time.perf_counter()
        analysis_id = f"RCA-{uuid.uuid4().hex[:12].upper()}"
        window = build_correlation_window(
            context.started_at,
            pre_minutes=pre_minutes,
            incident_minutes=incident_minutes,
            post_minutes=post_minutes,
            mode=mode,
        )

        # 1. Generate hypotheses scoped to incident + downstream graph
        t0 = time.perf_counter()
        candidates = self.candidate_generator.generate(context, max_hops=max_hops)
        t_cand = (time.perf_counter() - t0) * 1000

        scope_services = sorted({c.service_name for c in candidates if c.cause_category != "UNKNOWN_CAUSE"})
        if not scope_services:
            scope_services = context.affected_services

        # 2. Gather multi-modal evidence from existing adapters (no fabricated data!)
        t1 = time.perf_counter()
        metrics = self.metric_analyzer.analyze_services(
            scope_services,
            window_minutes=max(15, pre_minutes + incident_minutes),
            now_utc=window.analysis_cutoff,
        )
        t_metrics = (time.perf_counter() - t1) * 1000

        t2 = time.perf_counter()
        logs, loki_unavail = self.log_analyzer.analyze_services(
            scope_services,
            start_utc=window.pre_start,
            end_utc=window.analysis_cutoff,
        )
        t_logs = (time.perf_counter() - t2) * 1000

        t3 = time.perf_counter()
        traces, tempo_avail = self.trace_analyzer.analyze_services(scope_services, max_traces_per_service=3)
        t_traces = (time.perf_counter() - t3) * 1000

        # Annotate runtime-observed edges on dependency graph
        for tr in traces:
            for u, v in tr.edges_observed:
                self.graph.record_runtime_edge(u, v)

        # 3. Classify evidence per candidate
        t4 = time.perf_counter()
        bundles = self.evaluator.evaluate(
            context=context,
            candidates=candidates,
            metrics=metrics,
            logs=logs,
            traces=traces,
            loki_unavailable_services=loki_unavail,
            tempo_available=tempo_avail,
        )
        t_eval = (time.perf_counter() - t4) * 1000

        # 4. Deterministic interpretable ranking.
        # Preserve ranker-v1.0 as baseline when behavioral invariants are absent or disabled;
        # use ranker-v1.1 when real behavioral invariant evaluations are incorporated.
        t5 = time.perf_counter()
        has_inv_ev = bool(context.invariant_evaluations)
        active_ranker = self.ranker
        baseline_v1_comparison: dict[str, Any] | None = None
        if has_inv_ev and self.ranker.include_invariants:
            base_ranker = RankingEngine(weights=self.ranker.weights, include_invariants=False)
            base_status, base_ranked = base_ranker.rank(bundles)
            baseline_v1_comparison = {
                "ranking_version": base_ranker.version,
                "analysis_status": base_status,
                "top_candidates": [
                    {"rank": c.rank_position, "cause_code": c.candidate_code, "raw_score": c.raw_score}
                    for c in base_ranked[:3]
                ],
            }
        elif not has_inv_ev and self.ranker.include_invariants:
            active_ranker = RankingEngine(weights=self.ranker.weights, include_invariants=False)
        status, ranked = active_ranker.rank(bundles)
        t_rank = (time.perf_counter() - t5) * 1000

        # 5. Collect propagation paths from primary affected service to top candidates
        dep_paths: dict[str, list[list[str]]] = {}
        primary = context.primary_service_name or (context.affected_services[0] if context.affected_services else None)
        if primary:
            for rc in ranked[:5]:
                dep_paths[rc.candidate_code] = self.graph.propagation_paths(primary, rc.service_name, max_hops=4)

        limitations = [
            "Relative ranking scores are heuristic weights (NOT calibrated probabilities; deferred to Phase 7).",
            "Dependency edges and temporal co-occurrence indicate correlation, not experimentally proven causation.",
        ]
        if has_inv_ev:
            limitations.append(
                "Behavioral invariant violations are observed symptoms (is_symptom_only=True), NOT proven root causes."
            )
        if loki_unavail:
            limitations.append(f"Loki logs unavailable for: {', '.join(loki_unavail)}.")
        if not tempo_avail:
            limitations.append("Tempo trace backend was unavailable during analysis.")
        if context.source == "MANUAL_TEST":
            limitations.append("Incident is marked MANUAL_TEST (not automatically triggered by anomaly detection).")

        explanation = build_rca_explanation(
            analysis_id=analysis_id,
            context=context,
            window_start=window.pre_start,
            window_end=window.analysis_cutoff,
            window_mode=window.mode,
            analysis_status=status,
            ranking_version=active_ranker.version,
            graph_version=self.graph.version,
            ranked_candidates=ranked,
            dependency_paths=dep_paths,
            limitations=limitations,
        )
        explanation["behavioral_invariants_evaluated"] = len(context.invariant_evaluations)
        if baseline_v1_comparison is not None:
            explanation["baseline_comparison_ranker_v1"] = baseline_v1_comparison

        timings = {
            "candidate_generation_ms": round(t_cand, 2),
            "metrics_ms": round(t_metrics, 2),
            "logs_ms": round(t_logs, 2),
            "traces_ms": round(t_traces, 2),
            "evidence_eval_ms": round(t_eval, 2),
            "ranking_ms": round(t_rank, 2),
            "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
        }
        return RcaAnalysisOutput(
            analysis_id=analysis_id,
            analysis_status=status,
            ranked_candidates=ranked,
            explanation=explanation,
            timings_ms=timings,
            graph_version=self.graph.version,
            ranking_version=active_ranker.version,
        )
