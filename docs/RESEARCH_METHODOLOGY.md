# AURA-Ops — Research Methodology (`RESEARCH_METHODOLOGY.md`)

> **Date:** `2026-12-26` | **Scope:** Phase 12E Reproducible Evaluation Protocol

## 1. Evidence Stratification (Never Pooled!)
Every result is tagged and kept separate:
1. **`LIVE_DEVELOPMENT`** (`F01`, `P12D-D6A7A639_live.json`): read-only steady-state baseline on shared dev stack (`8` warm-up + `24` steady GETs).
2. **`TELEMETRY_REPLAY`** (`F02`, `F03`, `F05–F09`): raw Prom/Loki/Tempo payloads replayed through unmodified Phase 4 adapters + real `DetectionEngine` + real `RcaEngine`.
3. **`FIXTURE_BASED`** (`F10`, `F11`, HTTP-200 behavioral benchmark): declarative invariant evaluations against synthetic business observations.
4. **`SIMULATED`** (`F04`, `F12`, `remediation_eval.py`): `SIMULATION_ONLY` execution and `EXPERT_PRIOR` active observability.
5. **`NON_CIRCULAR_SYNTHETIC`** (`calib=60`, `test=40`, `seed=2027`): shifted world dynamics (`MILD`/`MODERATE`/`SEVERE` attenuation, `RUSH`/`ADMIN_MIX` false noise, `8%` missing `INCONCLUSIVE`, `14%` unexpected flips, `±25%` cost jitter) learned strictly on `calib` and tested strictly on held-out `test`.
6. **Excluded Historical:** `RUN-A6592069.*` (excluded due to Phase 11 hardcoded `rank=1`; audited automatically by [validator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/datasets/validator.py)).

## 2. Ground-Truth & Leakage Controls
- Runtime inputs (`ExperimentScenarioInput`, `extra="forbid"`) and fixtures carry zero `ground_truth_*` fields.
- Tie-aware fractional mid-rank scoring (`compute_tie_aware_rank`); absent/`UNKNOWN_CAUSE` candidates receive `None` (`0.0` reciprocal rank in MRR).
- Normal-only training splits (`N=120` for Isolation Forest; `calib=60` for empirical likelihoods) are strictly disjoint from held-out test splits (`N=60` / `N=40`).

## 3. Statistical Protocol
- Descriptive stats: `n`, mean, median, std, IQR, `P50`, `P95`.
- Paired tests: Wilcoxon signed-rank (`zero_method="wilcox"`), exact binomial McNemar (`Top-1`), paired bootstrap 95% CIs (`2,000` resamples), paired Cohen's `d`, matched-pairs rank-biserial `r`.
- Multiple comparisons: **Holm-Bonferroni** step-down correction (`m=6`, family-wise `α=0.05`).

## 4. Figure Provenance
Generated `15` publication-style academic vector SVG figures (`fig01`–`fig15`, Okabe-Ito colorblind-safe palette, white background, axes/units/legends/sample sizes) + CSV source tables in `research/tables/`. *(PNG 300 DPI / PDF conversion omitted because `matplotlib`/`Pillow` are not installed in `backend/.venv`.)*
