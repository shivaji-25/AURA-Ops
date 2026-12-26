# AURA-Ops — Phase 12D Experiment Dataset Specification (`EXPERIMENT_DATASET.md`)

> **Run ID:** `P12D-D6A7A639` | **Config Version:** `exp-phase12d-v1.0` | **Random Seed:** `42`  
> **Date:** `2026-12-26` | **Rule:** Live and synthetic/replay datasets are exported to **strictly separate files**. Historical `RUN-A6592069.*` files remain untouched and excluded from RCA evaluation under `RUN-A6592069_VALIDITY_NOTICE.json`.

---

## 1. Exported Dataset Files (`experiments/results/`)

| Dataset File | Execution Modes | Rows | Purpose |
| :--- | :--- | :-: | :--- |
| [P12D-D6A7A639_live.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_live.json) | `LIVE_DEVELOPMENT` | `1` (`F01`) | Live read-only baseline against shared dev stack (`0` false alerts, `INV-06=PASSED`) |
| [P12D-D6A7A639_live.csv](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_live.csv) | `LIVE_DEVELOPMENT` | `1` (`F01`) | Flat tabular companion to live JSON |
| [P12D-D6A7A639_replay.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_replay.json) | `TELEMETRY_REPLAY`, `FIXTURE_BASED`, `SIMULATED` | `11` (`F02`–`F12`) | Zero-leakage genuine engine replay & simulation dataset (incl. `details` breakdown) |
| [P12D-D6A7A639_replay.csv](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_replay.csv) | `TELEMETRY_REPLAY`, `FIXTURE_BASED`, `SIMULATED` | `11` (`F02`–`F12`) | Flat tabular companion to replay JSON |
| [RUN-A6592069.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/RUN-A6592069.json) / `.csv` | *Historical Phase 11* | `12` | **Preserved — INVALID for RCA accuracy** (see [RUN-A6592069_VALIDITY_NOTICE.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/RUN-A6592069_VALIDITY_NOTICE.json)) |

---

## 2. Schema (`Phase12DDatasetRecord`, Pydantic v2 `extra="forbid"`)

Defined in [phase12d_schema.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/phase12d_schema.py). All unavailable values stay `null` (never fabricated zeros):

`run_id`, `experiment_id`, `scenario_id`, `execution_mode`, `random_seed`, `timestamp_utc`, `target_service`, `ground_truth_fault`, `ground_truth_service`, `detection_result`, `detection_latency_ms`, `predicted_root_cause`, `predicted_service`, `ground_truth_rank`, `rca_latency_ms`, `initial_entropy`, `final_entropy`, `entropy_reduction`, `selected_probes`, `probe_count`, `estimated_cost`, `measured_overhead`, `behavioral_status`, `simulated_recovery_status`, `restoration_status`, `evidence_references`, `configuration_version`, plus supplemental JSON `details` (`rca_analysis_id`, `ranking_version`, `ranker_v1_0_top`, `ground_truth_rank_v1_0`, `ground_truth_rank_before_diag`, `ground_truth_rank_after_diag`, `top1_exact_match`, `unknown_cause_predicted`, `tied_candidates`, `top_5_candidates`, `belief_provenance`, `likelihood_provenance`, `total_registered_probes`, `excluded_probes`, `probe_steps`, `stopping_reason`, `behavioral_anomaly_kinds`, `remediation`, `is_real_execution`).

---

## 3. Automated Integrity & Separation Rules

Enforced by [evidence_validator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/evaluation/evidence_validator.py):

- `probe_count == len(selected_probes)`
- `abs(entropy_reduction - (initial_entropy - final_entropy)) <= 1e-4`
- `ground_truth_rank >= 1.0` whenever non-null
- `NORMAL_BASELINE` (`F01`) always has `ground_truth_rank = null`
- `details.is_real_execution` is always `false` (`SIMULATION_ONLY`)
- Live and replay datasets are written to distinct files so Phase 12E **never** pools synthetic/fixture runs into live-infrastructure headline metrics.
