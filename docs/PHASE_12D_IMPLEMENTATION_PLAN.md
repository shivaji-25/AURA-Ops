# AURA-Ops — Phase 12D Implementation Plan (`PHASE_12D_IMPLEMENTATION_PLAN.md`)

> **Status:** **PLAN ONLY — AWAITING APPROVAL** (no new live fault injection or `experiment_runner.py` rewrite executed yet).  
> **Prerequisites Checked:** `experiments/runners/experiment_runner.py`, `experiments/scenarios/catalog.py`, `backend/app/rca/`, `backend/app/diagnostics/`, `backend/app/invariants/`, and `research/` inspected directly on `2026-12-26`.

---

## 1. Critical Finding from Code Inspection (`experiment_runner.py`)

While Phase 12B contained `F02`–`F11` (`rca_top_candidate=None`, `rca_ground_truth_rank=None`), **one residual leakage bug remains** at [experiment_runner.py:251-252](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/runners/experiment_runner.py#L251-L252):

- `F12` still hardcodes **`rca_ground_truth_rank=1`** instead of computing the actual rank of the ground-truth cause inside `upd.posterior_beliefs`!
- Additionally, `F02`–`F09` pass `top_cause_category=sc.ground_truth_fault` directly into `recommend_recovery(...)` ([line 141](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/runners/experiment_runner.py#L141)), bypassing the real `RcaEngine` completely.
- **Historical Containment:** Existing `RUN-A6592069.json`/`.csv` remain **permanently excluded** from RCA accuracy evaluation (governed by `experiments/results/RUN-A6592069_VALIDITY_NOTICE.json`).

---

## 2. Genuine, Zero-Leakage RCA Integration Architecture

```text
  [ScenarioSpec] ──(workload / fixture / telemetry ONLY; NO ground_truth_fault!)──┐
                                                                                   ▼
                                                                     [Prediction Pipeline]
                                                                     • DetectionEngine (Th / Z v1.1 / IF)
                                                                     • InvariantEvaluationEngine
                                                                     • RcaEngine (ranker-v1.1 + v1.0 baseline)
                                                                     • DiagnosticsService (IG/Cost, bounded)
                                                                                   │
                                                                    (ranked_candidates, entropy,
                                                                     selected_probes, latencies)
                                                                                   ▼
  [ScenarioLabels] ──(ground_truth_fault, target_service)──► [Post-Hoc Evaluator ONLY]
                                                             • Compute ground_truth_rank (with tie rules)
                                                             • Preserve UNKNOWN_CAUSE / None honestly
                                                             • Pass ONLY predicted top cause to remediation!
```

### Required Refactors (Authorized Once Phase 12D Starts)

1. **Separate Label Store (`experiments/config/labels.py`):** Split `ground_truth_fault` and `ground_truth_service` out of the prediction input dataclass into a separate read-only label dictionary consumed strictly **after** `RcaEngine.analyze()` returns.
2. **Real `RcaEngine` Invocation (`experiments/runners/rca_adapter.py`):**
   - For `LIVE_FEASIBLE` scenarios: construct a real `IncidentContext` (using live Prom/Loki/Tempo adapters + real `InvariantEvaluation` snapshots) and call `RcaEngine.analyze()` directly.
   - For `FIXTURE_BASED` scenarios: inject deterministic mock adapters (`FixturePrometheusAdapter`, `FixtureLokiAdapter`, `FixtureTempoAdapter`) implementing the exact adapter interface so the **real** `MetricEvidenceAnalyzer`, `LogEvidenceAnalyzer`, `TraceEvidenceAnalyzer`, `CandidateGenerator`, `EvidenceEvaluator`, and `RankingEngine` execute end-to-end without label access!
3. **Post-Hoc Ranking Function:** Compute `rca_ground_truth_rank` (exact fractional/tie-aware rank), `rca_top_candidate`, `is_unknown_cause`, and `analysis_status`. Missing/inconclusive predictions stay `None` / `UNKNOWN_CAUSE`.
4. **Fix `F12` Hardcoded Rank (`line 252`):** Compute rank of `(ground_truth_fault, target_service)` strictly from sorted `upd.posterior_beliefs` (with explicit tie-breaking rule documented).
5. **Fix Remediation Leakage (`line 141`):** Pass `predicted_top_cause` (never `sc.ground_truth_fault`) into `recommend_recovery()`.
6. **Exclude Invalid Historical Runs:** Enforce `exclude_invalid_runs(run_manifest)` inside `research/` so `RUN-A6592069` can never accidentally enter Phase 12E headline metrics.
7. **Leakage Regression Tests (`experiments/tests/test_label_leakage_guard.py`):**
   - Assert prediction input objects lack `ground_truth_*` attributes.
   - Flip/scramble ground-truth labels and verify predicted `ranked_candidates`, `raw_score`, `probes_selected`, and `simulation_outcome` remain **byte-identical**.
   - Measure real `detection_latency_ms`, `rca_latency_ms`, and `diagnostic_latency_ms` via `time.perf_counter()`.

---

## 3. Isolated Experiment Environment Plan (Resource-Conscious)

### Current Verified Host Capacity (`2026-12-26`)

| Resource | Measured Value | Implication |
| :--- | :--- | :--- |
| Physical RAM | `15.69 GB` total / **`0.49 GB` free** | **CANNOT** spawn a second 15-container stack |
| Virtual Memory | `30.39 GB` total / `4.54 GB` free | Heavy paging risk under parallel builds/faults |
| Docker Desktop Ceiling | `12 CPUs` / **`7.602 GiB` RAM** | Live 15 containers use **`3,504.45 MiB` (~`3.42 GiB`)** |
| Disk `C:` Free | `67.24 GB` free (`236.22 GB` used) | Adequate for small temp volumes & CSV/JSON logs |

### Minimal Isolated Subset Strategy

- **Never duplicate** the full 15-container stack on this host while free physical RAM is `< 2 GB`.
- **Two-tier execution model:**
  1. **Tier A — Real Engine + Synthetic Adapter Replay (0 extra RAM):** Executes `F02–F12` through the real `DetectionEngine`, `RcaEngine`, `ProbeSelector`, `InvariantEvaluationEngine`, and `RemediationService` using realistic telemetry fixtures + zero-leakage post-hoc ranking.
  2. **Tier B — Optional Minimal Live Isolated Pilot (separate Compose project `-p aura-exp`):** Only when `FreeRAM_GB >= 2.0` (e.g. closing background apps or using a cloud VM), start only:
     - `mysql-exp` (`tmpfs` or disposable `aura_exp_db` volume, `--innodb-buffer-pool-size=64M`, `mem_limit: 256m`)
     - `catalog-service-exp` (`mem_limit: 384m`, synthetic seed movie/theater)
     - `api-gateway-exp` (`mem_limit: 320m`, routed only to `catalog-service-exp`)
     - Internal-only network `aura_exp_net`, **zero external SMTP/Razorpay/Azure calls**, **zero dev volume mounts**, hard `timeout`, automated `docker compose -p aura-exp down -v` cleanup after verification. *(Never run `-v` on `mycinebook`!)*

---

## 4. Complete `F01–F12` Experimental Matrix

| ID | Scenario | Target | Test Method | Resources | Expected Evidence | Ground Truth | Safety Limits | Cleanup & Restoration | Classification |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **`F01`** | Normal workload | `catalog-service` | Bounded read-only GETs + `INV-06` check | Existing stack (`0` extra MB) | Baseline Prom metrics, `0` 5xx, `INV-06=PASSED` | `NORMAL_BASELINE` | `≤10` GETs, `≤30s` | Read-only; verify `/health` `200` | **`LIVE_FEASIBLE`** *(dev control; not isolated clone)* |
| **`F02`** | CPU pressure | `catalog-service` | Real `RcaEngine` on CPU fixture (optional cgroup throttle in Tier B) | `0` MB (Tier A) / `~1 GB` (Tier B) | `process_cpu_usage` spike, Th+Z+IF | `CPU_SATURATION` | Tier B: `≤20s`, abort free RAM `<256 MB` | Discard fixture / remove throttle & verify `cpu < 0.3` | **`FIXTURE_ONLY`** *(Tier B `LIVE_FEASIBLE` if RAM≥2 GB)* |
| **`F03`** | Memory pressure | `booking-service` | Fixture heap series through real `RcaEngine` | `0` MB | `jvm_heap_used_bytes` spike, detector disagreement | `MEMORY_PRESSURE` | **No** host OOM/heap stress when free RAM `<2 GB` | Discard fixture | **`FIXTURE_ONLY`** |
| **`F04`** | Service unavailability | `booking-service` | Simulated outage through real `RcaEngine` + `SIM_ONLY` restart | `0` MB | `service_up=0`, dependency failure, `VERIFIED_SUCCESS` | `SERVICE_UNAVAILABLE` | Never stop dev containers | Confirm real `booking-service` `UP` | **`SIMULATED`** |
| **`F05`** | API latency | `catalog-service` | Fixture latency series + optional Tier B proxy sleep | `0` MB (Tier A) / `~1 GB` (Tier B) | `http_latency_p95` spike, slow trace span | `DOWNSTREAM_LATENCY` | Tier B: `≤30s`, max `2s` delay | Remove delay & verify avg latency restored | **`FIXTURE_ONLY`** *(Tier B `LIVE_FEASIBLE`)* |
| **`F06`** | DB pool pressure | `booking-service` | Fixture HikariCP `active/max` spike through real `RcaEngine` | `0` MB | HikariCP `≥0.90`, `DB_POOL_EXHAUSTION` | `DB_POOL_EXHAUSTION` | Zero real dev DB saturation | Discard fixture | **`FIXTURE_ONLY`** |
| **`F07`** | Slow DB operations | `mysql-db` | Fixture SQL span `≥250 ms` + latency series | `0` MB | Slow JDBC trace, `SLOW_DATABASE` | `SLOW_DATABASE` | Zero real locks on `cinebook-mysql` | Discard fixture | **`FIXTURE_ONLY`** |
| **`F08`** | Dependency delay | `catalog-service` | Cyclic graph fixture (`catalog ↔ booking`) through real `RcaEngine` | `0` MB | Downstream slow trace + `DEPENDENCY_FAILURE` | `DEPENDENCY_FAILURE` | Zero dev network shaping | Discard fixture | **`FIXTURE_ONLY`** |
| **`F09`** | HTTP error spike | `payment-service` | Fixture 5xx error ratio + ERROR log lines through real `RcaEngine` | `0` MB | `http_error_ratio` spike + exception log | `APP_EXCEPTION` | Zero real payment calls | Discard fixture | **`FIXTURE_ONLY`** |
| **`F10`** | Incorrect HTTP 200 | `api-gateway` | Fixture `INV-06` returning HTTP 200 + `NORMAL` infra (live `INV-06=404` control separate) | `0` MB | `BEHAVIORAL_ANOMALY`, `AUTHORIZATION_POLICY_BYPASS` | `AUTHORIZATION_POLICY_BYPASS` | Never weaken real gateway filter | Discard fixture; verify live `INV-06=404` | **`FIXTURE_ONLY`** |
| **`F11`** | Missing booking result | `booking-service` | Fixture `INV-01` (`booking_record_exists=False`, HTTP 200, `NORMAL` infra) | `0` MB | `BEHAVIORAL_ANOMALY`, `DATA_CONSISTENCY_VIOLATION` | `DATA_CONSISTENCY_VIOLATION` | Zero `cinebook_*` writes | Discard fixture | **`FIXTURE_ONLY`** *(live RO check `BLOCKED` by `12C-06`)* |
| **`F12`** | Ambiguous diagnosis | `catalog-service` | Tied real `RcaEngine` output → real `ProbeSelector` (`IG/Cost`, fixed rank calculation) | `0` MB | `H₀`, selected probes, `H_final`, `ΔH`, cost | Defined per trial in `labels.py` | Pure read-only / in-memory; label-blind | Pure in-memory; verify normalization | **`SIMULATED`** |

### Dataset Record Schema (Exported JSON + CSV)

Each record captures: `run_id`, `experiment_id`, `scenario_id`, `random_seed`, `workload`, `classification` (`LIVE_ISOLATED` | `LIVE_DEVELOPMENT` | `FIXTURE_BASED` | `SIMULATED` | `BLOCKED` | `UNSUPPORTED`), `ground_truth_fault`, `ground_truth_service` *(stored post-hoc)*, `detector_results`, `rca_top_candidate`, `rca_ground_truth_rank`, `rca_status`, `ranking_version`, `baseline_v1_top`, `initial_entropy_bits`, `probes_selected`, `final_entropy_bits`, `entropy_reduction_bits`, `probe_cost`, `behavioral_status`, `simulation_outcome`, `detection_latency_ms`, `rca_latency_ms`, `diagnostic_latency_ms`, `cleanup_status`, `restoration_status`, `provenance`.

---

## 5. Stop Condition & Approval Required

Do **not** modify `experiments/runners/experiment_runner.py` or execute any Tier B live fault scenario until the developer explicitly approves **Phase 12D** and [EXPERIMENT_SAFETY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_SAFETY.md).
