# AURA-Ops — Phase 12 Scientific Research Evaluation Report (`PHASE_12_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-25  
> **Provenance:** **`SYNTHETIC_BENCHMARK_EXPERT_PRIOR_NOT_REAL_CALIBRATION`**  
> **Artifacts:** `research/results/phase12_evaluation.json`, `research/tables/active_observability_comparison.csv`, `research/figures/active_obs_{mrr,entropy_reduction,cost}.svg`  
> **Tests:** `research/tests/test_research_evaluation.py` (**`3/3` PASSED in `9.99s`**)

---

## 1. Active Observability Comparison (`N = 30` Paired Synthetic Trials, `budget = 2`, `12%` Noise, Seed `2026`)

All 7 strategies were evaluated on **identical** incident priors, ground-truth causes, and noisy probe outcomes:

| Strategy | Top-1 | Top-3 | MRR | Mean ΔH (bits) | Mean Cost | Mean Probes | Brier |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `NO_ADDITIONAL_PROBES` | `0.167` | `0.300` | `0.348` | `0.0000` | `0.00` | `0.00` | `0.8608` |
| `RANDOM` | `0.267` | `0.567` | `0.502` | `0.7379` | `2.80` | `2.00` | `0.7358` |
| `FIXED_ORDER` | `0.300` | `0.700` | `0.556` | `0.7418` | `2.50` | `2.00` | `0.6834` |
| `COST_ONLY` | `0.500` | `0.567` | `0.624` | `1.1336` | `1.90` | `2.00` | `0.5874` |
| `IG_ONLY` | `0.400` | `0.800` | `0.636` | `1.2694` | `2.28` | `2.00` | `0.5662` |
| **`IG_OVER_COST` (AURA-Ops)** | **`0.433`** | **`0.867`** | **`0.668`** | **`1.2912`** | **`2.10`** | **`2.00`** | **`0.5449`** |
| `ALWAYS_ON` (unbudgeted) | `0.567` | `1.000` | `0.778` | `1.9191` | `8.70` | `6.00` | `0.4369` |

### Paired Statistical Comparisons (`IG_OVER_COST` vs. Baselines)

| Comparison | MRR Mean Diff | Paired Bootstrap 95% CI | Wilcoxon `p`-value | Interpretation |
| :--- | :---: | :---: | :---: | :--- |
| vs `NO_ADDITIONAL_PROBES` | `+0.3194` | `[+0.2051, +0.4446]` | **`0.000045`** | Supported (synthetic) |
| vs `RANDOM` | `+0.1652` | `[+0.0297, +0.3039]` | **`0.026133`** | Supported (uncorrected α=0.05) |
| vs `FIXED_ORDER` | `+0.1122` | `[-0.0250, +0.2567]` | `0.085801` | Inconclusive |
| vs `COST_ONLY` | `+0.0433` | `[-0.0817, +0.1633]` | `0.421122` | Not significant (`COST_ONLY` had higher Top-1) |
| vs `IG_ONLY` | `+0.0317` | `[-0.0033, +0.0917]` | `0.285049` | Not significant (lower mean cost `2.10` vs `2.28`) |
| vs `ALWAYS_ON` | `-0.1100` | `[-0.2139, -0.0167]` | **`0.041559`** | `ALWAYS_ON` higher MRR at **`4.14×` cost** (`8.70` vs `2.10`) |

---

## 2. Research Questions Summary (Honest Assessment)

- **RQ1 (Does active observability improve RCA accuracy?):** **MIXED / SUPPORTED vs NONE & RANDOM (synthetic).** `IG_OVER_COST` strongly beats `NO_ADDITIONAL_PROBES` (`+0.3194` MRR) and `RANDOM` (`+0.1652` MRR), while differences vs `FIXED_ORDER`, `COST_ONLY`, and `IG_ONLY` are inconclusive at `N=30`.
- **RQ2 (Does `IG/Cost` reduce collection overhead?):** **SUPPORTED vs `ALWAYS_ON` & `IG_ONLY` (synthetic).** Uses **`24.1%`** of `ALWAYS_ON` cost (`2.10` vs `8.70`) while capturing **`85.9%`** of `ALWAYS_ON` MRR (`0.668` vs `0.778`).
- **RQ3 (Can behavioral invariants detect functional failures missed by infra monitoring?):** **SUPPORTED (fixture + live `INV-06` control).** `F10`/`F11` demonstrate `HTTP 200` + `NORMAL` infra violations caught; live coverage remains `1/11` pending RO DB view approval.
- **RQ4 (Does progressive verification reduce unsafe simulated recoveries?):** **SUPPORTED (`SIMULATION_ONLY`).** Missing RO DB invariants remain `None` (never faked `True`), and unapproved/high-risk/unknown-blast actions are blocked or escalated.
- **RQ5 (Computational overhead on constrained hardware?):** **SUPPORTED.** Live 15-container stack `~3.3 GiB`; offline `N=30` benchmark executed in `232.71 ms`; Phase 8 invariant batch `4.96 s` / `46.2 MB` RSS.

---

## 3. Threats to Validity & Remaining Requirements

- Outcomes in the `N=30` benchmark were sampled from noisy `EXPERT_PRIOR` tables (`12%` flip noise), **not** live production multi-fault traces.
- **Real-world scientific validation** requires: (a) approved read-only views for the 8 DB-dependent invariants, (b) live isolated fault injection on higher-RAM hardware, and (c) empirically calibrated likelihood tables.
- **Do not claim global research novelty or real MTTR gains** from these synthetic results.
