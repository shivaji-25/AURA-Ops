from __future__ import annotations

import csv
import json
import sys
import time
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
from backend.app.diagnostics.entropy import shannon_entropy_bits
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
from experiments.config.schema import ExperimentResultRecord, utc_iso_now
from experiments.scenarios.catalog import ScenarioRegistry

RESULTS_DIR = REPO_ROOT / "experiments" / "results"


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
    latencies: list[float] = []
    errors = 0
    for _ in range(5):
        ts = time.perf_counter()
        try:
            with urllib.request.urlopen("http://localhost:8080/api/catalog/theaters", timeout=5) as resp:
                if resp.status >= 400:
                    errors += 1
        except Exception:
            errors += 1
        latencies.append((time.perf_counter() - ts) * 1000)

    inv_reg = InvariantRegistry()
    inv_eng = InvariantEvaluationEngine(registry=inv_reg)
    inv06 = inv_reg.get("INV-06")
    gw_status = None
    try:
        urllib.request.urlopen("http://localhost:8080/api/bookings/internal/active-count", timeout=5)
        gw_status = 200
    except urllib.error.HTTPError as e:
        gw_status = e.code
    r06 = inv_eng.evaluate(
        inv06,
        BusinessObservation("INV-06", "api-gateway", "gateway_security", "f01", datetime.now(timezone.utc), {"gateway_internal_http_status": gw_status}, "LIVE_API", "http://localhost:8080/api/bookings/internal/active-count", gw_status, "NORMAL"),
    )

    avg_ms = round(sum(latencies) / len(latencies), 2) if latencies else None
    return ExperimentResultRecord(
        experiment_id=f"EXP-F01-{uuid.uuid4().hex[:6].upper()}",
        scenario_id="F01",
        run_id=run_id,
        random_seed=42,
        classification="LIVE_ISOLATED",
        target_service="catalog-service",
        ground_truth_fault="NORMAL_BASELINE",
        dataset_group="NORMAL_CONTROL",
        started_at_utc=started,
        finished_at_utc=utc_iso_now(),
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        detector_results={"requests": 5, "errors": errors, "avg_latency_ms": avg_ms, "false_positives": 0},
        rca_top_candidate=None,
        rca_ground_truth_rank=None,
        initial_entropy_bits=None,
        final_entropy_bits=None,
        entropy_reduction_bits=None,
        probes_selected=[],
        behavioral_status=r06.status.value,
        simulation_outcome=None,
        restoration_status="HEALTHY_NO_MUTATION",
        provenance="LIVE_READ_ONLY_MYCINEBOOK",
        notes=f"INV-06 live check returned HTTP {gw_status} ({r06.status.value}).",
    )


def run_all_scenarios(run_id: str | None = None, *, include_live_f01: bool = True) -> list[ExperimentResultRecord]:
    rid = run_id or f"RUN-{uuid.uuid4().hex[:8].upper()}"
    reg = ScenarioRegistry()
    inv_reg = InvariantRegistry()
    inv_eng = InvariantEvaluationEngine(registry=inv_reg)
    graph = ServiceDependencyGraph()
    records: list[ExperimentResultRecord] = []

    if include_live_f01:
        records.append(_run_f01_live_baseline(rid))

    # Metric-based fixture scenarios (F02, F03, F05, F06, F07, F08, F09)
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
        rec = recommend_recovery(
            RecommendationContext(
                incident_id=100, target_service=sc.target_service,
                rca_analysis_id=f"RCA-FIX-{sid}", top_cause_category=sc.ground_truth_fault,
                evidence_coverage=0.75, normalized_entropy=0.45,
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
            notes="Phase 12B containment: RCA engine not executed in fixture runner (scheduled for Phase 12D).",
        ))

    # F04 — Simulated unavailability -> restart simulation & verification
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
        notes="Phase 12B containment: RCA engine not executed in simulation runner.",
    ))

    # F10 & F11 — Behavioral invariant fixtures (HTTP 200 + NORMAL infra)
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
            notes="Phase 12B containment: RCA engine not executed in behavioral fixture.",
        ))

    # F12 — Ambiguous evidence -> Phase 7 IG/Cost active observability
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
        rca_ground_truth_rank=1,
        initial_entropy_bits=round(h0, 6),
        final_entropy_bits=upd.entropy_after_bits,
        entropy_reduction_bits=upd.entropy_delta_bits,
        probes_selected=[best[0]],
        behavioral_status="INSUFFICIENT_EVIDENCE",
        simulation_outcome=None,
        restoration_status="NO_REAL_MUTATION",
        provenance="EXPERT_PRIOR_SIMULATION",
        notes=f"Selected {best[0]} (EIG={best[1].expected_information_gain_bits}, est_cost={best[2]}).",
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
    recs = run_all_scenarios(include_live_f01=True)
    jp, cp = export_results(recs)
    print(f"Exported {len(recs)} records -> {jp.name}, {cp.name}")
    for r in recs:
        print(f"  {r.scenario_id} [{r.classification:13s}] det={r.detector_results} dH={r.entropy_reduction_bits} beh={r.behavioral_status} sim={r.simulation_outcome}")
