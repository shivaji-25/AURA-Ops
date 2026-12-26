# AURA-Ops — Research Validity Audit (`RESEARCH_VALIDITY_AUDIT.md`)

> **Date:** 2026-12-25 | **Auditor:** Independent Phase 12A Source & Statistical Verification

## 1. Exact Reproduction Verification (`task-1647`)

Re-running `_run_active_obs_benchmark(n_trials=30, budget_probes=2, seed=2026)` matched `research/results/phase12_evaluation.json` **exactly (`exact_match=True` on all 7 strategies)**:

- `NO_ADDITIONAL_PROBES`: `MRR=0.3484`, `Top-1=0.1667`, `Top-3=0.3000`, `cost=0.00`
- `RANDOM`: `MRR=0.5025`, `Top-1=0.2667`, `Top-3=0.5667`, `cost=2.8033`
- `FIXED_ORDER`: `MRR=0.5556`, `Top-1=0.3000`, `Top-3=0.7000`, `cost=2.50`
- `COST_ONLY`: `MRR=0.6244`, `Top-1=0.5000`, `Top-3=0.5667`, `cost=1.90`
- `IG_ONLY`: `MRR=0.6361`, `Top-1=0.4000`, `Top-3=0.8000`, `cost=2.2833`
- **`IG_OVER_COST`:** `MRR=0.6678`, `Top-1=0.4333`, `Top-3=0.8667`, `cost=2.10` (**`24.14%`** of `ALWAYS_ON` cost `8.70`)
- `ALWAYS_ON`: `MRR=0.7778`, `Top-1=0.5667`, `Top-3=1.0000`, `cost=8.70`

## 2. Holm-Bonferroni Multiple-Comparison Correction (`m = 6`, α = `0.05`)

Previously reported Wilcoxon `p`-values were **uncorrected**. Applying Holm-Bonferroni correction materially changes the conclusions:

| Comparison vs `IG_OVER_COST` | Raw `p` | Holm-Adjusted `p` | Significant at α = 0.05? |
| :--- | :---: | :---: | :---: |
| `NO_ADDITIONAL_PROBES` | `0.000045` | **`0.000270`** | **Yes ✅** |
| `RANDOM` | `0.026133` | **`0.130665`** | **No ❌ (loses significance!)** |
| `ALWAYS_ON` | `0.041559` | **`0.166236`** | **No ❌ (loses significance!)** |
| `FIXED_ORDER` | `0.085801` | `0.257403` | No ❌ |
| `IG_ONLY` | `0.285049` | `0.570098` | No ❌ |
| `COST_ONLY` | `0.421122` | `0.570098` | No ❌ |

## 3. Critical Threats to Validity

1. **Model-Match Circularity:** `research/evaluation/benchmark_runner.py` samples outcomes from **`OutcomeLikelihoodModel`** (the exact same `EXPERT_PRIOR` table used by `IG_OVER_COST` for probe selection and Bayesian updating), with only 12% uniform flip noise. This biases performance in favor of Bayesian IG methods compared to real mis-specified environments.
2. **Phase 11 Ground-Truth Leakage:** `experiments/runners/experiment_runner.py` hardcodes `rca_top_candidate = sc.ground_truth_fault` and `rca_ground_truth_rank = 1` for `F02–F11` instead of invoking `RcaEngine`.
3. **`F01` Misclassification:** `F01` ran against the shared live development stack (`localhost:8080`), **not** an isolated separate Docker Compose stack. It should be labeled `LIVE_DEV_MEASUREMENT`.
4. **Missing Baselines & Ablations:** `B1` (`metrics_only`), `B2` (`metrics_logs`), `B3` (`metrics_logs_traces`), and ablations `A2`–`A7` are **not yet implemented** in `research/`.
5. **Uncalibrated Models:** Isolation Forest is `TRAINED` (not held-out `EVALUATED`); probe likelihoods are `EXPERT_PRIOR` (not empirically calibrated); `8/11` behavioral invariants lack live DB evidence.

## 4. Scientific Conclusion

Current evidence **supports engineering feasibility** and **strongly rejects claiming publication-grade superiority over `RANDOM`, `FIXED_ORDER`, `COST_ONLY`, or `IG_ONLY`**. Fixing circularity, completing `B1–B5`/`A2–A7`, approving RO DB evidence views, and collecting real isolated fault runs are mandatory before making empirical research claims.
