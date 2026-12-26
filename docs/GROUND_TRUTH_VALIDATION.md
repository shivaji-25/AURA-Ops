# AURA-Ops — Ground-Truth Isolation & Validation (`GROUND_TRUTH_VALIDATION.md`)

> **Date:** `2026-12-26` | **Status:** **VERIFIED BY AUTOMATED LABEL-FLIP TEST**  
> **Scope:** Documents how Phase 12D eliminated the Phase 11 hardcoded `rca_top_candidate = sc.ground_truth_fault` and `rca_ground_truth_rank = 1` defects.

---

## 1. Architectural Separation (Zero Leakage)

```text
ExperimentScenarioInput (extra="forbid" — NO ground_truth_* keys)
   │  + ScenarioTelemetryFixture (NO ground_truth_* keys)
   ▼
[Replay/Live Phase 4 Adapters] → [DetectionEngine] → [InvariantEvaluationEngine]
                                        │
                                        ▼
                            [IncidentContext (label-free)]
                                        │
                                        ▼
                   [Real RcaEngine: ranker-v1.1 & ranker-v1.0]
                                        │
                                        ▼
              [Active Diagnostics (9 probes; IG/Cost, EXPERT_PRIOR)]
                                        │
                                        ▼
               [SIMULATION_ONLY Remediation (predicted cause ONLY)]
                                        │
                                        ▼  (predictions frozen)
           labels.py ──► [ground_truth_evaluator.py] (POST-HOC ONLY!)
```

### Fixed Residual Leakage Sites
1. [experiment_runner.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/runners/experiment_runner.py): Removed `top_cause_category=sc.ground_truth_fault` from legacy `F02–F09` remediation calls and replaced hardcoded `rca_ground_truth_rank=1` in legacy `F12` with `rank_belief_distribution(...)`.
2. [phase12d_schema.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/phase12d_schema.py): `ExperimentScenarioInput` uses Pydantic `extra="forbid"` so passing `ground_truth_fault` raises `ValidationError`.
3. [labels.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/labels.py): Isolated label store imported **only** by [ground_truth_evaluator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/evaluation/ground_truth_evaluator.py).
4. [ranking_evaluator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/evaluation/ranking_evaluator.py): Implements tie-aware fractional mid-rank scoring (`1.5` for a 2-way tie at 1st place; `None` for absent or `UNKNOWN_CAUSE` predictions).

---

## 2. Empirical Proof (`test_predictions_are_byte_identical_when_ground_truth_labels_flip`)

Running `F06` twice via `_execute_single_phase12d_scenario()` with opposing labels (`("DB_POOL_EXHAUSTION", "booking-service")` vs. `("CPU_SATURATION", "payment-service")`) asserted:
- `predicted_root_cause`, `predicted_service`, `detection_result` (excluding wall-clock `detected_at`), `selected_probes`, `initial_entropy`, `final_entropy`, `simulated_recovery_status`, and `top_5_candidates` were **100% identical**.
- `ground_truth_rank` changed cleanly (`1.0` vs. `None` / non-1st), proving labels enter strictly post-hoc.

## 3. Historical Containment Preserved

`RUN-A6592069.json` / `.csv` remain untouched on disk and permanently excluded from RCA accuracy reporting per [RUN-A6592069_VALIDITY_NOTICE.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/RUN-A6592069_VALIDITY_NOTICE.json).
