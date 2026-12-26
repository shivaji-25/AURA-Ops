from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import httpx

from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from backend.app.rca import IncidentContext, RankingEngine, RcaEngine, ServiceDependencyGraph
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

BASELINE_IDS: tuple[str, ...] = ("B1", "B2", "B3", "B4", "B5", "AURA_OPS_FULL")


def _unavailable_loki() -> LokiAdapter:
    return LokiAdapter("http://disabled-loki", transport=httpx.MockTransport(lambda req: httpx.Response(503)))


def _unavailable_tempo() -> TempoAdapter:
    return TempoAdapter("http://disabled-tempo", transport=httpx.MockTransport(lambda req: httpx.Response(503)))


def run_rca_baselines(*, random_seed: int = 42, include_scenarios: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Run B1–B5 and Complete AURA-Ops fairly on identical F02–F12 replay/fixture/sim incidents.

    ZERO ground-truth information is passed to any adapter, RCA engine, or probe selector.
    """
    target_ids = include_scenarios or tuple(f"F{i:02d}" for i in range(2, 13))
    sc_by_id = {s.scenario_id: s for s in build_phase12d_scenario_inputs(random_seed=random_seed)}
    per_baseline: dict[str, list[dict[str, Any]]] = {b: [] for b in BASELINE_IDS}

    for inc_idx, sid in enumerate(target_ids, start=2001):
        sc = sc_by_id[sid]
        fx = get_fixture_payload(sid)
        full_adapters = build_replay_adapters(fx, use_probe_overrides=False)
        probe_adapters = build_replay_adapters(fx, use_probe_overrides=True)
        obs_now = fx.base_time_utc + timedelta(seconds=fx.step_sec * 11)

        det = run_detection_on_adapters(
            prometheus=full_adapters.prometheus,
            service_name=sc.target_service,
            now_utc=obs_now,
            window_minutes=10,
            step_sec=fx.step_sec,
            max_staleness_sec=3600.0,
        )
        inv = evaluate_invariants_for_scenario(fx, incident_id=inc_idx)

        gt = get_ground_truth_for_evaluation_only(sid)

        for bid in BASELINE_IDS:
            t0 = time.perf_counter()
            use_logs = bid in ("B2", "B3", "B4", "B5", "AURA_OPS_FULL")
            use_traces = bid in ("B3", "B4", "B5", "AURA_OPS_FULL")
            use_invariants = bid in ("B4", "B5", "AURA_OPS_FULL")

            prom = full_adapters.prometheus
            loki = full_adapters.loki if use_logs else _unavailable_loki()
            tempo = full_adapters.tempo if use_traces else _unavailable_tempo()

            ctx = IncidentContext(
                incident_id=inc_idx,
                incident_key=f"BSL-{bid}-{sid}",
                title=f"{bid} on {sid}",
                source="AUTO_DETECTED",
                status="OPEN",
                severity=sc.severity,
                primary_service_name=sc.target_service,
                primary_service_id=None,
                affected_services=sorted(set(sc.affected_services)),
                started_at=sc.incident_started_at,
                anomalies=list(det.anomalies_for_rca),
                invariant_evaluations=list(inv.evaluation_dicts) if use_invariants else [],
                detector_disagreements=list(det.detector_summary["disagreement_details"]),
            )
            eng = RcaEngine(
                graph=ServiceDependencyGraph(),
                prometheus=prom,
                loki=loki,
                tempo=tempo,
                ranking_engine=RankingEngine(include_invariants=use_invariants),
            )
            rca_out = eng.analyze(ctx, pre_minutes=15, incident_minutes=15, mode="ONLINE", max_hops=2)

            probe_cost = 0.0
            probe_count = 0
            measured_lat_ms = 0.0
            delta_h = 0.0
            final_rank: float | None = None

            ranked_compact = [
                {"cause_category": c.cause_category, "service_name": c.service_name, "raw_score": c.raw_score}
                for c in rca_out.ranked_candidates
            ]
            initial_rank = compute_tie_aware_rank(
                ranked_compact, ground_truth_fault=gt.ground_truth_fault, ground_truth_service=gt.ground_truth_service
            )

            if bid in ("B4", "B5", "AURA_OPS_FULL"):
                strat = "FIXED_ORDER" if bid == "B4" else ("IG_OVER_COST" if bid == "AURA_OPS_FULL" else "FIXED_ORDER")
                max_p = 6 if bid == "B5" else 2
                budget = 20.0 if bid == "B5" else 5.0
                diag = run_active_diagnostics(
                    ranked_candidates=rca_out.ranked_candidates,
                    target_service=sc.target_service,
                    adapters=probe_adapters,
                    max_probes=max_p,
                    cost_budget=budget,
                    strategy=strat,
                    random_seed=random_seed,
                )
                probe_cost = diag.estimated_cost_total
                probe_count = diag.probe_count
                measured_lat_ms = float(diag.measured_overhead.get("latency_ms", 0.0))
                delta_h = float(diag.entropy_reduction_bits or 0.0)
                final_rank = rank_belief_distribution(
                    diag.final_beliefs, ground_truth_fault=gt.ground_truth_fault, ground_truth_service=gt.ground_truth_service
                )
                # Fall back to initial ranking only if belief scope omitted GT
                if final_rank is None and initial_rank is not None:
                    final_rank = initial_rank
            else:
                final_rank = initial_rank

            top = rca_out.ranked_candidates[0] if rca_out.ranked_candidates else None
            svc_ok = bool(top is not None and top.service_name == gt.ground_truth_service and top.cause_category != "UNKNOWN_CAUSE")
            cat_ok = bool(top is not None and top.cause_category == gt.ground_truth_fault)
            unknown = bool(top is None or top.cause_category == "UNKNOWN_CAUSE")
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            per_baseline[bid].append(
                {
                    "scenario_id": sid,
                    "execution_mode": sc.execution_mode.value,
                    "initial_rank": initial_rank,
                    "final_rank": final_rank,
                    "predicted_cause": top.cause_category if top else None,
                    "predicted_service": top.service_name if top else None,
                    "service_localization_ok": svc_ok,
                    "category_ok": cat_ok,
                    "unknown_cause": unknown,
                    "evidence_coverage": float(top.evidence_coverage) if top else 0.0,
                    "probe_count": probe_count,
                    "estimated_cost": round(probe_cost, 4),
                    "measured_probe_latency_ms": round(measured_lat_ms, 2),
                    "entropy_reduction_bits": round(delta_h, 6),
                    "latency_ms": lat_ms,
                }
            )

    summary: list[dict[str, Any]] = []
    for bid in BASELINE_IDS:
        rows = per_baseline[bid]
        init_s = compute_rca_summary([r["initial_rank"] for r in rows])
        fin_s = compute_rca_summary([r["final_rank"] for r in rows])
        n = len(rows)
        summary.append(
            {
                "baseline": bid,
                "n": n,
                "rca_initial_top1": init_s["top1"],
                "rca_initial_mrr": init_s["mrr"],
                "final_top1": fin_s["top1"],
                "final_top3": fin_s["top3"],
                "final_mrr": fin_s["mrr"],
                "service_loc_acc": round(sum(1 for r in rows if r["service_localization_ok"]) / n, 4) if n else None,
                "category_acc": round(sum(1 for r in rows if r["category_ok"]) / n, 4) if n else None,
                "unknown_cause_rate": round(sum(1 for r in rows if r["unknown_cause"]) / n, 4) if n else None,
                "incorrect_attr_rate": round(
                    sum(1 for r in rows if (not r["unknown_cause"]) and not (r["service_localization_ok"] and r["category_ok"])) / n, 4
                ) if n else None,
                "mean_evidence_coverage": round(sum(r["evidence_coverage"] for r in rows) / n, 4) if n else None,
                "mean_probes": round(sum(r["probe_count"] for r in rows) / n, 2) if n else None,
                "mean_cost": round(sum(r["estimated_cost"] for r in rows) / n, 4) if n else None,
                "mean_delta_h": round(sum(r["entropy_reduction_bits"] for r in rows) / n, 4) if n else None,
                "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 2) if n else None,
            }
        )

    return {
        "provenance": "TELEMETRY_REPLAY_FIXTURE_SIMULATED_NOT_LIVE_ISOLATED",
        "scenarios": list(target_ids),
        "summary": summary,
        "per_baseline": per_baseline,
    }
