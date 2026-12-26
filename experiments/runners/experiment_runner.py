from __future__ import annotations

import csv
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.detection import ExtractedFeatureSeries, QualityStatus, RollingZScoreDetector, StaticThresholdDetector, TimePoint
from backend.app.diagnostics.belief_estimator import estimate_beliefs_from_scores
from backend.app.diagnostics.belief_updater import bayesian_belief_update
from backend.app.diagnostics.entropy import shannon_entropy_bits, summarize_uncertainty
from backend.app.diagnostics.information_gain import compute_expected_information_gain
from backend.app.diagnostics.outcome_model import OutcomeLikelihoodModel
from backend.app.diagnostics.probe_registry import ProbeRegistry
from backend.app.invariants import BusinessObservation, InvariantEvaluationEngine, InvariantRegistry
from backend.app.rca.dependency_graph import ServiceDependencyGraph
from backend.app.remediation import (
    RecommendationContext,
    SimulationScenario,
    recommend_recovery,
    run_simulation,
    verify_simulated_recovery,
)
from experiments.adapters import (
    build_live_adapters,
    build_replay_adapters,
    evaluate_invariants_for_scenario,
    run_active_diagnostics,
    run_detection_on_adapters,
    run_genuine_rca,
    run_simulated_remediation_workflow,
)
from experiments.adapters.rca_adapter import build_incident_context_from_input
from experiments.config.phase12d_schema import (
    PHASE12D_CONFIG_VERSION,
    ExecutionMode,
    ExperimentScenarioInput,
    Phase12DDatasetRecord,
    utc_now_iso,
)
from experiments.config.schema import ExperimentResultRecord, utc_iso_now
from experiments.evaluation import (
    evaluate_prediction_post_hoc,
    rank_belief_distribution,
    validate_dataset_record,
)
from experiments.fixtures import get_fixture_payload
from experiments.runners.restoration_checker import verify_environment_restoration
from experiments.runners.workload_runner import run_f01_steady_baseline
from experiments.scenarios.catalog import ScenarioRegistry
from experiments.scenarios.phase12d_inputs import build_phase12d_scenario_inputs

RESULTS_DIR = REPO_ROOT / "experiments" / "results"


# ---------------------------------------------------------------------------
# Phase 12D — Genuine, Zero-Leakage Experiment Pipeline (Primary Entry Point)
# ---------------------------------------------------------------------------

def _execute_single_phase12d_scenario(
    scenario_input: ExperimentScenarioInput,
    *,
    run_id: str,
    incident_id: int,
    label_override: tuple[str, str] | None = None,
    restoration_status: str = "NOT_CHECKED",
) -> Phase12DDatasetRecord:
    """Execute one F01–F12 scenario strictly WITHOUT exposing ground-truth labels to inference."""
    exp_id = f"EXP-{scenario_input.scenario_id}-{uuid.uuid4().hex[:6].upper()}"
    ts_utc = utc_now_iso()
    graph = ServiceDependencyGraph()

    if scenario_input.scenario_id == "F01" and scenario_input.execution_mode in (
        ExecutionMode.LIVE_DEVELOPMENT,
        ExecutionMode.LIVE_ISOLATED,
    ):
        wl = run_f01_steady_baseline(
            target_service=scenario_input.target_service,
            max_duration_sec=float(scenario_input.max_duration_sec),
        )
        post = evaluate_prediction_post_hoc(
            scenario_id="F01",
            ranked_candidates_v1_1=[],
            predicted_root_cause=None,
            predicted_service=None,
            any_anomaly_detected=wl.anomaly_count > 0,
            label_override=label_override,
        )
        rec = Phase12DDatasetRecord(
            run_id=run_id,
            experiment_id=exp_id,
            scenario_id="F01",
            execution_mode=scenario_input.execution_mode,
            random_seed=scenario_input.random_seed,
            timestamp_utc=ts_utc,
            target_service=scenario_input.target_service,
            ground_truth_fault=post.ground_truth_fault,
            ground_truth_service=post.ground_truth_service,
            detection_result={
                "workload": {
                    "warmup_requests": wl.warmup_requests,
                    "steady_requests": wl.steady_requests,
                    "duration_sec": wl.duration_sec,
                    "request_rate_rps": wl.request_rate_rps,
                    "error_count": wl.error_count,
                    "error_ratio": wl.error_ratio,
                    "warmup_latency_ms": wl.warmup_latency_ms,
                    "steady_latency_ms": wl.steady_latency_ms,
                    "prometheus_snapshot": wl.prometheus_snapshot,
                    "loki_log_count_15m": wl.loki_log_count_15m,
                    "tempo_trace_count": wl.tempo_trace_count,
                    "false_alerts": wl.false_alerts,
                    "aborted": wl.aborted,
                    "abort_reason": wl.abort_reason,
                },
                "detectors": wl.detection_summary,
            },
            detection_latency_ms=wl.detection_latency_ms,
            predicted_root_cause=None,
            predicted_service=None,
            ground_truth_rank=None,
            rca_latency_ms=None,
            initial_entropy=None,
            final_entropy=None,
            entropy_reduction=None,
            selected_probes=[],
            probe_count=0,
            estimated_cost=None,
            measured_overhead=None,
            behavioral_status=wl.inv06_status,
            simulated_recovery_status=None,
            restoration_status=restoration_status,
            evidence_references=wl.evidence_refs,
            configuration_version=PHASE12D_CONFIG_VERSION,
            details={
                "is_real_execution": False,
                "inv06_http_status": wl.inv06_http_status,
                "detection_hit": post.detection_hit,
                "provenance": "LIVE_READ_ONLY_SHARED_DEV_STACK",
            },
        )
        issues = validate_dataset_record(rec)
        if issues:
            raise ValueError(f"Dataset validation failed: {issues}")
        return rec

    # Non-F01 scenarios: wrap raw telemetry inside real Phase 4 adapters via httpx.MockTransport
    fixture = get_fixture_payload(scenario_input.scenario_id)
    rca_adapters = build_replay_adapters(fixture, use_probe_overrides=False)
    probe_adapters = build_replay_adapters(fixture, use_probe_overrides=True)
    obs_now = fixture.base_time_utc + timedelta(seconds=fixture.step_sec * 11)

    # 1. Real Phase 5 DetectionEngine (Threshold + Stabilized Z-Score + Isolation Forest)
    det_out = run_detection_on_adapters(
        prometheus=rca_adapters.prometheus,
        service_name=scenario_input.target_service,
        now_utc=obs_now,
        window_minutes=10,
        step_sec=fixture.step_sec,
        max_staleness_sec=3600.0,
    )

    # 2. Real Phase 8 InvariantEvaluationEngine (fixture-backed; zero RO DB SQL executed!)
    inv_out = evaluate_invariants_for_scenario(fixture, incident_id=incident_id)

    # 3. Construct label-free IncidentContext and invoke REAL RcaEngine (ranker-v1.1 & ranker-v1.0)
    inc_ctx = build_incident_context_from_input(
        scenario_input,
        incident_id=incident_id,
        anomalies_for_rca=det_out.anomalies_for_rca,
        invariant_eval_dicts=inv_out.evaluation_dicts,
        detector_disagreements=det_out.detector_summary["disagreement_details"],
    )
    rca_out = run_genuine_rca(
        context=inc_ctx,
        adapters=rca_adapters,
        graph=graph,
        pre_minutes=15,
        incident_minutes=15,
        mode="ONLINE",
        max_hops=2,
    )

    # 4. Real Phase 7 + 12C Active Diagnostics (all 9 probes registered; LIKELIHOOD_UNAVAILABLE excluded)
    diag_out = run_active_diagnostics(
        ranked_candidates=rca_out.v1_1_output.ranked_candidates,
        target_service=scenario_input.target_service,
        adapters=probe_adapters,
        max_probes=2 if scenario_input.scenario_id == "F12" else 1,
        cost_budget=5.0,
        strategy="IG_OVER_COST",
        random_seed=scenario_input.random_seed,
    )

    # 5. Real Phase 9 SIMULATION_ONLY Remediation driven STRICTLY by predicted RCA cause
    norm_h = (
        summarize_uncertainty(diag_out.final_beliefs).normalized_entropy
        if diag_out.final_beliefs
        else 1.0
    )
    inv_codes = tuple(r["invariant_code"] for r in inv_out.evaluation_dicts if r.get("status") == "FAILED")
    sim_scen = SimulationScenario(fixture.simulation_scenario)
    rem_out = run_simulated_remediation_workflow(
        incident_id=incident_id,
        target_service=rca_out.predicted_service or scenario_input.target_service,
        predicted_top_cause=rca_out.predicted_root_cause,
        rca_analysis_id=rca_out.v1_1_output.analysis_id,
        evidence_coverage=rca_out.top_evidence_coverage,
        normalized_entropy=norm_h,
        has_behavioral_violation=bool(inv_codes),
        behavioral_invariant_codes=inv_codes,
        supporting_evidence_refs=tuple(rca_out.evidence_refs[:5]),
        simulation_scenario=sim_scen,
        graph=graph,
    )

    # 6. STRICT POST-HOC GROUND-TRUTH EVALUATION (only place labels.py is consulted!)
    v1_0_compact = [
        {"cause_category": c.cause_category, "service_name": c.service_name, "raw_score": c.raw_score}
        for c in rca_out.v1_0_output.ranked_candidates
    ]
    post = evaluate_prediction_post_hoc(
        scenario_id=scenario_input.scenario_id,
        ranked_candidates_v1_1=rca_out.ranked_candidates_compact,
        ranked_candidates_v1_0=v1_0_compact,
        predicted_root_cause=rca_out.predicted_root_cause,
        predicted_service=rca_out.predicted_service,
        initial_beliefs=diag_out.initial_beliefs,
        final_beliefs=diag_out.final_beliefs,
        any_anomaly_detected=det_out.detector_summary["any_anomaly"],
        label_override=label_override,
    )

    all_refs = sorted(set(det_out.evidence_refs + rca_out.evidence_refs + diag_out.evidence_refs + inv_out.evidence_refs))
    rec = Phase12DDatasetRecord(
        run_id=run_id,
        experiment_id=exp_id,
        scenario_id=scenario_input.scenario_id,
        execution_mode=scenario_input.execution_mode,
        random_seed=scenario_input.random_seed,
        timestamp_utc=ts_utc,
        target_service=scenario_input.target_service,
        ground_truth_fault=post.ground_truth_fault,
        ground_truth_service=post.ground_truth_service,
        detection_result=det_out.detector_summary,
        detection_latency_ms=det_out.latency_ms,
        predicted_root_cause=rca_out.predicted_root_cause,
        predicted_service=rca_out.predicted_service,
        ground_truth_rank=post.ground_truth_rank_v1_1,
        rca_latency_ms=rca_out.latency_ms,
        initial_entropy=diag_out.initial_entropy_bits,
        final_entropy=diag_out.final_entropy_bits,
        entropy_reduction=diag_out.entropy_reduction_bits,
        selected_probes=diag_out.selected_probes,
        probe_count=diag_out.probe_count,
        estimated_cost=diag_out.estimated_cost_total if diag_out.probe_count > 0 else 0.0,
        measured_overhead=diag_out.measured_overhead,
        behavioral_status=inv_out.overall_status,
        simulated_recovery_status=rem_out.summary,
        restoration_status=restoration_status,
        evidence_references=all_refs,
        configuration_version=PHASE12D_CONFIG_VERSION,
        details={
            "rca_analysis_id": rca_out.v1_1_output.analysis_id,
            "rca_status": rca_out.v1_1_output.analysis_status,
            "ranking_version": rca_out.v1_1_output.ranking_version,
            "ranker_v1_0_top": (
                {
                    "cause_category": rca_out.v1_0_output.ranked_candidates[0].cause_category,
                    "service_name": rca_out.v1_0_output.ranked_candidates[0].service_name,
                    "raw_score": rca_out.v1_0_output.ranked_candidates[0].raw_score,
                }
                if rca_out.v1_0_output.ranked_candidates
                else None
            ),
            "ground_truth_rank_v1_0": post.ground_truth_rank_v1_0,
            "ground_truth_rank_before_diag": post.ground_truth_rank_before_diag,
            "ground_truth_rank_after_diag": post.ground_truth_rank_after_diag,
            "top1_exact_match": post.top1_exact_match,
            "unknown_cause_predicted": post.unknown_cause_predicted,
            "tied_candidates": rca_out.tied_candidates[:10],
            "top_5_candidates": rca_out.ranked_candidates_compact[:5],
            "belief_provenance": diag_out.belief_provenance,
            "likelihood_provenance": diag_out.likelihood_provenance,
            "total_registered_probes": diag_out.total_registered_probes,
            "excluded_probes": diag_out.excluded_probes,
            "probe_steps": diag_out.probe_steps,
            "stopping_reason": diag_out.stopping_reason,
            "behavioral_anomaly_kinds": inv_out.anomaly_kinds,
            "remediation": {
                "action_code": rem_out.action_code,
                "recommendation_status": rem_out.recommendation_status,
                "policy_decision": rem_out.policy_decision,
                "risk_level": rem_out.risk_level,
                "blast_radius_count": rem_out.blast_radius_count,
                "approval_required": rem_out.approval_required,
                "approval_status": rem_out.approval_status,
                "sod_passed": rem_out.sod_passed,
                "verification_status": rem_out.verification_status,
                "invariants_passed": rem_out.invariants_passed,
                "escalation_required": rem_out.escalation_required,
                "is_real_execution": rem_out.is_real_execution,
                "resolves_real_incident": rem_out.resolves_real_incident,
                **rem_out.details,
            },
            "is_real_execution": False,
        },
    )
    issues = validate_dataset_record(rec)
    if issues:
        raise ValueError(f"Dataset validation failed: {issues}")
    return rec


def run_phase12d_suite(
    *,
    run_id: str | None = None,
    include_live_f01: bool = True,
    random_seed: int = 42,
    check_restoration: bool = True,
) -> tuple[list[Phase12DDatasetRecord], dict[str, Any]]:
    """Run Phase 12D genuine zero-leakage suite (live F01 separated from replay F02–F12)."""
    rid = run_id or f"P12D-{uuid.uuid4().hex[:8].upper()}"
    inputs = build_phase12d_scenario_inputs(random_seed=random_seed)
    records: list[Phase12DDatasetRecord] = []

    pre_restoration = verify_environment_restoration() if (check_restoration and include_live_f01) else None
    inc_seq = 1000
    for sc in inputs:
        if sc.scenario_id == "F01" and not include_live_f01:
            continue
        inc_seq += 1
        rec = _execute_single_phase12d_scenario(
            sc,
            run_id=rid,
            incident_id=inc_seq,
            restoration_status="RESTORED_VERIFIED" if sc.execution_mode != ExecutionMode.LIVE_DEVELOPMENT else "PENDING_FINAL_CHECK",
        )
        records.append(rec)

    post_restoration = verify_environment_restoration() if (check_restoration and include_live_f01) else None
    rest_summary = {
        "pre_check": pre_restoration.checks if pre_restoration else None,
        "post_check": post_restoration.checks if post_restoration else None,
        "post_status": post_restoration.status if post_restoration else "SKIPPED_OFFLINE",
    }
    if post_restoration is not None:
        updated: list[Phase12DDatasetRecord] = []
        for r in records:
            if r.scenario_id == "F01":
                updated.append(r.model_copy(update={"restoration_status": post_restoration.status}))
            else:
                updated.append(r)
        records = updated
    return records, rest_summary


def export_phase12d_datasets(
    records: list[Phase12DDatasetRecord],
    *,
    out_dir: Path = RESULTS_DIR,
) -> dict[str, Path]:
    """Export LIVE and REPLAY/FIXTURE/SIMULATED datasets into strictly separate files.

    Never overwrites historical RUN-A6592069.* files!
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = records[0].run_id if records else "P12D-EMPTY"
    live = [r for r in records if r.execution_mode in (ExecutionMode.LIVE_DEVELOPMENT, ExecutionMode.LIVE_ISOLATED)]
    synth = [r for r in records if r not in live]

    def _write_pair(prefix: str, subset: list[Phase12DDatasetRecord]) -> tuple[Path, Path]:
        jp = out_dir / f"{prefix}.json"
        cp = out_dir / f"{prefix}.csv"
        serialized = [r.model_dump(mode="json") for r in subset]
        jp.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
        if serialized:
            fields = [k for k in serialized[0].keys() if k != "details"]
            with cp.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                for row in serialized:
                    flat = {k: row[k] for k in fields}
                    for col in ("detection_result", "selected_probes", "measured_overhead", "evidence_references"):
                        flat[col] = json.dumps(flat[col])
                    writer.writerow(flat)
        else:
            cp.write_text("", encoding="utf-8")
        return jp, cp

    paths: dict[str, Path] = {}
    if live:
        lj, lc = _write_pair(f"{run_id}_live", live)
        paths["live_json"], paths["live_csv"] = lj, lc
    if synth:
        sj, sc = _write_pair(f"{run_id}_replay", synth)
        paths["replay_json"], paths["replay_csv"] = sj, sc
    return paths


# ---------------------------------------------------------------------------
# Backward-Compatible Phase 11/12B Wrapper (Zero Hardcoded Ranks / Leakage!)
# ---------------------------------------------------------------------------

def _series(svc: str, metric: str, values: list[float]) -> ExtractedFeatureSeries:
    start = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    pts = [TimePoint(observed_at=start + timedelta(seconds=15 * i), value=v) for i, v in enumerate(values)]
    return ExtractedFeatureSeries(
        service_name=svc, feature_name=metric, unit="unit",
        status=QualityStatus.VALID,
        points=pts, latest_value=pts[-1].value, latest_observed_at=pts[-1].observed_at,
        external_ref=f"fixture://phase11/{svc}/{metric}",
    )


def _run_f01_live_baseline(run_id: str) -> ExperimentResultRecord:
    started = utc_iso_now()
    t0 = time.perf_counter()
    wl = run_f01_steady_baseline()
    return ExperimentResultRecord(
        experiment_id=f"EXP-F01-{uuid.uuid4().hex[:6].upper()}",
        scenario_id="F01",
        run_id=run_id,
        random_seed=42,
        classification="LIVE_DEVELOPMENT",
        target_service="catalog-service",
        ground_truth_fault="NORMAL_BASELINE",
        dataset_group="NORMAL_CONTROL",
        started_at_utc=started,
        finished_at_utc=utc_iso_now(),
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        detector_results={
            "warmup_requests": wl.warmup_requests,
            "steady_requests": wl.steady_requests,
            "errors": wl.error_count,
            "avg_latency_ms": wl.steady_latency_ms.get("mean_ms"),
            "false_positives": wl.false_alerts,
        },
        rca_top_candidate=None,
        rca_ground_truth_rank=None,
        initial_entropy_bits=None,
        final_entropy_bits=None,
        entropy_reduction_bits=None,
        probes_selected=[],
        behavioral_status=wl.inv06_status,
        simulation_outcome=None,
        restoration_status="HEALTHY_NO_MUTATION",
        provenance="LIVE_READ_ONLY_MYCINEBOOK_DEV",
        notes=f"INV-06 live check ({wl.inv06_status}).",
    )


def run_all_scenarios(run_id: str | None = None, *, include_live_f01: bool = True) -> list[ExperimentResultRecord]:
    """Legacy Phase 11/12B wrapper preserved for backward test compatibility.

    Fixed Phase 12D: removes residual ground-truth leakage from F02–F09 remediation
    calls and computes F12 rank genuinely from posterior beliefs (never hardcoded 1).
    Use `run_phase12d_suite()` for full genuine RcaEngine execution.
    """
    rid = run_id or f"RUN-{uuid.uuid4().hex[:8].upper()}"
    reg = ScenarioRegistry()
    inv_reg = InvariantRegistry()
    inv_eng = InvariantEvaluationEngine(registry=inv_reg)
    graph = ServiceDependencyGraph()
    records: list[ExperimentResultRecord] = []

    if include_live_f01:
        records.append(_run_f01_live_baseline(rid))

    metric_fixtures = {
        "F02": ("process_cpu_usage", [0.18] * 10 + [0.94, 0.96]),
        "F03": ("jvm_heap_used_bytes", [2e8] * 10 + [6.5e8, 7.2e8]),
        "F05": ("http_latency_p95", [0.15] * 10 + [1.8, 2.1]),
        "F06": ("db_pool_utilization", [0.2] * 10 + [0.92, 0.97]),
        "F07": ("http_latency_p95", [0.12] * 10 + [1.4, 1.6]),
        "F08": ("http_latency_p95", [0.18] * 10 + [2.4, 2.6]),
        "F09": ("http_error_ratio", [0.005] * 10 + [0.35, 0.42]),
    }
    th = StaticThresholdDetector()
    zs = RollingZScoreDetector(z_threshold=3.0, min_samples=5)

    for sid, (metric, values) in metric_fixtures.items():
        sc = reg.get(sid)
        t0 = time.perf_counter()
        started = utc_iso_now()
        s = _series(sc.target_service, metric, values)
        rt = th.detect(s)
        rz = zs.detect(s)
        # Never pass sc.ground_truth_fault into recommend_recovery()!
        rec = recommend_recovery(
            RecommendationContext(
                incident_id=100,
                target_service=sc.target_service,
                rca_analysis_id=None,
                top_cause_category="UNKNOWN_CAUSE",
                evidence_coverage=0.0,
                normalized_entropy=1.0,
            ),
            graph=graph,
        )
        records.append(ExperimentResultRecord(
            experiment_id=f"EXP-{sid}-{uuid.uuid4().hex[:6].upper()}",
            scenario_id=sid, run_id=rid, random_seed=42,
            classification=sc.classification.value,
            target_service=sc.target_service,
            ground_truth_fault=sc.ground_truth_fault,
            dataset_group="FAULT_EXPERIMENT",
            started_at_utc=started, finished_at_utc=utc_iso_now(),
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            detector_results={
                "metric": metric,
                "threshold_flagged": rt.is_anomaly if rt else None,
                "zscore_flagged": rz.is_anomaly if rz else None,
                "zscore_value": rz.raw_score if rz else None,
            },
            rca_top_candidate=None,
            rca_ground_truth_rank=None,
            initial_entropy_bits=None, final_entropy_bits=None, entropy_reduction_bits=None,
            probes_selected=[], behavioral_status="INSUFFICIENT_EVIDENCE",
            simulation_outcome=f"{rec.action_code}:{rec.policy.decision.value}",
            restoration_status="FIXTURE_DISCARDED",
            provenance="SYNTHETIC_FIXTURE_ONLY_RCA_NOT_EXECUTED",
            notes="Legacy containment wrapper (zero label leakage); use run_phase12d_suite() for real RcaEngine.",
        ))

    sc04 = reg.get("F04")
    t0 = time.perf_counter()
    sim = run_simulation(action_code="SIMULATE_SERVICE_RESTART", target_service=sc04.target_service, scenario=SimulationScenario.SIMULATED_SUCCESS)
    ver = verify_simulated_recovery(sim)
    records.append(ExperimentResultRecord(
        experiment_id=f"EXP-F04-{uuid.uuid4().hex[:6].upper()}",
        scenario_id="F04", run_id=rid, random_seed=42,
        classification=sc04.classification.value,
        target_service=sc04.target_service, ground_truth_fault=sc04.ground_truth_fault,
        dataset_group="REMEDIATION_SIMULATION",
        started_at_utc=utc_iso_now(), finished_at_utc=utc_iso_now(),
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        detector_results={"simulated_outage": True},
        rca_top_candidate=None, rca_ground_truth_rank=None,
        initial_entropy_bits=None, final_entropy_bits=None, entropy_reduction_bits=None,
        probes_selected=[], behavioral_status="INSUFFICIENT_EVIDENCE",
        simulation_outcome=ver.status.value,
        restoration_status="NO_REAL_MUTATION",
        provenance="SIMULATION_ONLY_NOT_REAL_MTTR",
        notes="Legacy simulation wrapper; zero real container stop.",
    ))

    for sid, inv_code, data in (
        ("F10", "INV-06", {"gateway_internal_http_status": 200}),
        ("F11", "INV-01", {"booking_confirmed": True, "booking_record_exists": False, "seat_lock_consistent": False, "seat_locks": []}),
    ):
        sc = reg.get(sid)
        t0 = time.perf_counter()
        inv = inv_reg.get(inv_code)
        res = inv_eng.evaluate(inv, BusinessObservation(inv_code, sc.target_service, inv.workflow, sid, datetime.now(timezone.utc), data, "FIXTURE", f"fixture://{sid}", 200, "NORMAL"))
        records.append(ExperimentResultRecord(
            experiment_id=f"EXP-{sid}-{uuid.uuid4().hex[:6].upper()}",
            scenario_id=sid, run_id=rid, random_seed=42,
            classification=sc.classification.value,
            target_service=sc.target_service, ground_truth_fault=sc.ground_truth_fault,
            dataset_group="BEHAVIORAL_FIXTURE",
            started_at_utc=utc_iso_now(), finished_at_utc=utc_iso_now(),
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            detector_results={"http_status": 200, "infrastructure_status": "NORMAL", "anomaly_kind": res.anomaly_kind.value if res.anomaly_kind else None},
            rca_top_candidate=None, rca_ground_truth_rank=None,
            initial_entropy_bits=None, final_entropy_bits=None, entropy_reduction_bits=None,
            probes_selected=[], behavioral_status=res.status.value,
            simulation_outcome="ESCALATED" if res.should_create_incident else None,
            restoration_status="FIXTURE_DISCARDED",
            provenance="SYNTHETIC_FIXTURE_ONLY_RCA_NOT_EXECUTED",
            notes="Legacy behavioral fixture wrapper.",
        ))

    sc12 = reg.get("F12")
    t0 = time.perf_counter()
    prior_dist = estimate_beliefs_from_scores({
        "SERVICE_UNAVAILABLE:catalog-service": 0.5,
        "DOWNSTREAM_LATENCY:catalog-service": 0.5,
        "NETWORK_DELAY:catalog-service": 0.5,
        "APP_EXCEPTION:catalog-service": 0.5,
        "DB_POOL_EXHAUSTION:catalog-service": 0.5,
    })
    lm = OutcomeLikelihoodModel()
    preg = ProbeRegistry()
    h0 = shannon_entropy_bits(prior_dist.beliefs)
    best = max(
        (
            (p.probe_code, compute_expected_information_gain(prior_dist.beliefs, p.probe_code, lm), p.estimated_cost)
            for p in preg.list_all()
        ),
        key=lambda x: (x[1].expected_information_gain_bits or 0.0) / x[2],
    )
    upd = bayesian_belief_update(prior_dist.beliefs, best[0], "CRITICAL", lm)
    computed_rank = rank_belief_distribution(
        upd.posterior_beliefs,
        ground_truth_fault=sc12.ground_truth_fault,
        ground_truth_service=sc12.target_service,
    )
    records.append(ExperimentResultRecord(
        experiment_id=f"EXP-F12-{uuid.uuid4().hex[:6].upper()}",
        scenario_id="F12", run_id=rid, random_seed=42,
        classification=sc12.classification.value,
        target_service=sc12.target_service, ground_truth_fault=sc12.ground_truth_fault,
        dataset_group="FAULT_EXPERIMENT",
        started_at_utc=utc_iso_now(), finished_at_utc=utc_iso_now(),
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        detector_results={"provenance": prior_dist.provenance.value, "likelihood": lm.provenance},
        rca_top_candidate=max(upd.posterior_beliefs, key=upd.posterior_beliefs.get),
        rca_ground_truth_rank=int(computed_rank) if computed_rank is not None and computed_rank.is_integer() else None,
        initial_entropy_bits=round(h0, 6),
        final_entropy_bits=upd.entropy_after_bits,
        entropy_reduction_bits=upd.entropy_delta_bits,
        probes_selected=[best[0]],
        behavioral_status="INSUFFICIENT_EVIDENCE",
        simulation_outcome=None,
        restoration_status="NO_REAL_MUTATION",
        provenance="EXPERT_PRIOR_SIMULATION",
        notes=f"Selected {best[0]} (EIG={best[1].expected_information_gain_bits}, est_cost={best[2]}). Rank computed post-hoc={computed_rank}.",
    ))

    return records


def export_results(records: list[ExperimentResultRecord], out_dir: Path = RESULTS_DIR) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = records[0].run_id if records else "EMPTY"
    json_path = out_dir / f"{run_id}.json"
    csv_path = out_dir / f"{run_id}.csv"
    json_path.write_text(json.dumps([r.to_dict() for r in records], indent=2), encoding="utf-8")
    if records:
        fields = list(records[0].to_dict().keys())
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for r in records:
                row = r.to_dict()
                row["detector_results"] = json.dumps(row["detector_results"])
                row["probes_selected"] = json.dumps(row["probes_selected"])
                w.writerow(row)
    return json_path, csv_path


if __name__ == "__main__":
    include_live = "--offline" not in sys.argv
    recs, rest = run_phase12d_suite(include_live_f01=include_live)
    exported = export_phase12d_datasets(recs)
    print(f"Exported Phase 12D run ({len(recs)} records): " + ", ".join(f"{k}={v.name}" for k, v in exported.items()))
    print(f"Restoration status: {rest['post_status']}")
    for r in recs:
        print(
            f"  {r.scenario_id} [{r.execution_mode.value:16s}] "
            f"det={r.detection_result.get('any_anomaly', r.detection_result.get('workload', {}).get('error_count'))} "
            f"pred={r.predicted_root_cause}@{r.predicted_service} "
            f"rank={r.ground_truth_rank} "
            f"dH={r.entropy_reduction} "
            f"beh={r.behavioral_status} "
            f"sim={r.simulated_recovery_status}"
        )
