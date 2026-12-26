from __future__ import annotations

from datetime import timedelta
from typing import Any

from backend.app.rca import IncidentContext, RankingEngine, RcaEngine, ServiceDependencyGraph
from backend.app.rca.ranking_engine import RankingWeights
from backend.app.remediation import SimulationScenario, run_simulation, verify_simulated_recovery
from experiments.adapters import (
    build_replay_adapters,
    evaluate_invariants_for_scenario,
    run_active_diagnostics,
    run_detection_on_adapters,
)
from experiments.config.labels import get_ground_truth_for_evaluation_only
from experiments.evaluation import compute_tie_aware_rank, rank_belief_distribution
from experiments.fixtures import get_fixture_payload
from experiments.scenarios.phase12d_inputs import build_phase12d_scenario_inputs
from research.evaluation.metrics import compute_rca_summary

ABLATION_IDS: tuple[str, ...] = (
    "A1_COMPLETE",
    "A2_NO_INVARIANTS",
    "A3_NO_ACTIVE_OBS",
    "A4_NO_PROGRESSIVE_VERIFY",
    "A5_NO_DEP_GRAPH",
    "A6_NO_TEMPORAL_CORR",
    "A7_NO_DIAG_COST",
)


def _single_node_graph(service_name: str) -> ServiceDependencyGraph:
    """Isolated ablation graph with zero dependency edges (removes propagation traversal)."""
    g = ServiceDependencyGraph()
    to_remove = [n for n in list(g.graph.nodes) if n != service_name]
    g.graph.remove_nodes_from(to_remove)
    return g


def _simulated_false_closure_rate(*, progressive_verification: bool) -> float:
    all_scenarios = list(SimulationScenario)
    false_closures = 0
    for sc in all_scenarios:
        sim = run_simulation(action_code="SIMULATE_SERVICE_RESTART", target_service="booking-service", scenario=sc)
        if not progressive_verification:
            # Naive auto-close accepts any SIMULATED_COMPLETED action without checking post-state!
            auto_closed = sim.exec_status == "SIMULATED_COMPLETED"
            actually_ok = sc == SimulationScenario.SIMULATED_SUCCESS
            if auto_closed and not actually_ok:
                false_closures += 1
        else:
            ver = verify_simulated_recovery(sim)
            accepted = ver.status.value == "VERIFIED_SUCCESS"
            actually_ok = sc == SimulationScenario.SIMULATED_SUCCESS
            if accepted and not actually_ok:
                false_closures += 1
    return round(false_closures / len(all_scenarios), 4)


def run_ablation_study(*, random_seed: int = 42) -> dict[str, Any]:
    """Execute A1–A7 changing strictly ONE component at a time (isolated research code only)."""
    target_ids = tuple(f"F{i:02d}" for i in range(2, 13))
    sc_by_id = {s.scenario_id: s for s in build_phase12d_scenario_inputs(random_seed=random_seed)}
    summary: list[dict[str, Any]] = []
    details: dict[str, list[dict[str, Any]]] = {}

    for aid in ABLATION_IDS:
        use_invariants = aid != "A2_NO_INVARIANTS"
        use_active = aid != "A3_NO_ACTIVE_OBS"
        use_prog_verify = aid != "A4_NO_PROGRESSIVE_VERIFY"
        use_dep_graph = aid != "A5_NO_DEP_GRAPH"
        use_temporal = aid != "A6_NO_TEMPORAL_CORR"
        use_cost = aid != "A7_NO_DIAG_COST"

        rows: list[dict[str, Any]] = []
        for inc_idx, sid in enumerate(target_ids, start=3001):
            sc = sc_by_id[sid]
            fx = get_fixture_payload(sid)
            adapters = build_replay_adapters(fx, use_probe_overrides=False)
            probe_adapters = build_replay_adapters(fx, use_probe_overrides=True)
            obs_now = fx.base_time_utc + timedelta(seconds=fx.step_sec * 11)

            det = run_detection_on_adapters(
                prometheus=adapters.prometheus,
                service_name=sc.target_service,
                now_utc=obs_now,
                window_minutes=10,
                step_sec=fx.step_sec,
                max_staleness_sec=3600.0,
            )
            inv = evaluate_invariants_for_scenario(fx, incident_id=inc_idx)
            gt = get_ground_truth_for_evaluation_only(sid)

            affected = [sc.target_service] if not use_dep_graph else sorted(set(sc.affected_services))
            graph = _single_node_graph(sc.target_service) if not use_dep_graph else ServiceDependencyGraph()
            weights = RankingWeights(temporal_relevance=0.3 if use_temporal else 0.0)

            ctx = IncidentContext(
                incident_id=inc_idx,
                incident_key=f"ABL-{aid}-{sid}",
                title=f"{aid} on {sid}",
                source="AUTO_DETECTED",
                status="OPEN",
                severity=sc.severity,
                primary_service_name=sc.target_service,
                primary_service_id=None,
                affected_services=affected,
                started_at=sc.incident_started_at,
                anomalies=list(det.anomalies_for_rca),
                invariant_evaluations=list(inv.evaluation_dicts) if use_invariants else [],
                detector_disagreements=list(det.detector_summary["disagreement_details"]),
            )
            eng = RcaEngine(
                graph=graph,
                prometheus=adapters.prometheus,
                loki=adapters.loki,
                tempo=adapters.tempo,
                ranking_engine=RankingEngine(weights=weights, include_invariants=use_invariants),
            )
            rca_out = eng.analyze(
                ctx,
                pre_minutes=15 if use_temporal else 60,
                incident_minutes=15 if use_temporal else 60,
                mode="ONLINE" if use_temporal else "RETROSPECTIVE",
                max_hops=0 if not use_dep_graph else 2,
            )
            ranked_compact = [
                {"cause_category": c.cause_category, "service_name": c.service_name, "raw_score": c.raw_score}
                for c in rca_out.ranked_candidates
            ]
            init_rank = compute_tie_aware_rank(
                ranked_compact, ground_truth_fault=gt.ground_truth_fault, ground_truth_service=gt.ground_truth_service
            )
            final_rank = init_rank
            cost = 0.0
            dh = 0.0
            if use_active:
                diag = run_active_diagnostics(
                    ranked_candidates=rca_out.ranked_candidates,
                    target_service=sc.target_service,
                    adapters=probe_adapters,
                    max_probes=2,
                    cost_budget=5.0,
                    strategy="IG_OVER_COST" if use_cost else "IG_ONLY",
                    random_seed=random_seed,
                )
                cost = diag.estimated_cost_total
                dh = float(diag.entropy_reduction_bits or 0.0)
                b_rank = rank_belief_distribution(
                    diag.final_beliefs, ground_truth_fault=gt.ground_truth_fault, ground_truth_service=gt.ground_truth_service
                )
                if b_rank is not None:
                    final_rank = b_rank

            rows.append(
                {
                    "scenario_id": sid,
                    "initial_rank": init_rank,
                    "final_rank": final_rank,
                    "cost": round(cost, 4),
                    "delta_h": round(dh, 6),
                }
            )

        rca_s = compute_rca_summary([r["final_rank"] for r in rows])
        fc_rate = _simulated_false_closure_rate(progressive_verification=use_prog_verify)
        n = len(rows)
        summary.append(
            {
                "ablation": aid,
                "n": n,
                "top1": rca_s["top1"],
                "top3": rca_s["top3"],
                "mrr": rca_s["mrr"],
                "mean_cost": round(sum(r["cost"] for r in rows) / n, 4),
                "mean_delta_h": round(sum(r["delta_h"] for r in rows) / n, 4),
                "sim_false_closure_rate": fc_rate,
            }
        )
        details[aid] = rows

    return {
        "provenance": "ISOLATED_RESEARCH_ABLATION_REPLAY_NOT_PRODUCTION",
        "summary": summary,
        "details": details,
    }
