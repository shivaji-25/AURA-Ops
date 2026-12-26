# AURA-Ops — Statistical Analysis (`STATISTICAL_ANALYSIS.md`)

> **Date:** `2026-12-26` | **Correction:** Holm-Bonferroni (`m=6`, family-wise `α=0.05`) | **Source:** [phase12e_full_evaluation.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/results/phase12e_full_evaluation.json)

## 1. Historical Circular Synthetic Benchmark (`N=30`, `EXPERT_PRIOR`, `seed=2026`)
Preserved unchanged from [phase12_evaluation.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/results/phase12_evaluation.json) (`IG_OVER_COST` `MRR=0.6678`, `NONE` `0.3484`, `RANDOM` `0.5025`, `ALWAYS_ON` `0.7778`):

| Comparison (`IG_OVER_COST` vs.) | Raw `p` | Holm-Adjusted `p` | Significant (`α=0.05`)? |
| :--- | :---: | :---: | :---: |
| `NO_ADDITIONAL_PROBES` | `0.000045` | **`0.000270`** | **Yes** |
| `RANDOM` | `0.026133` | **`0.130665`** | **No** |
| `ALWAYS_ON` | `0.041559` | **`0.166236`** | **No** |
| `FIXED_ORDER` | `0.085801` | `0.257403` | No |
| `IG_ONLY` | `0.285049` | `0.570098` | No |
| `COST_ONLY` | `0.421122` | `0.570098` | No |

## 2. Non-Circular Mismatched-World Evaluation (`calib=60`, held-out `test=40`, `EMPIRICAL_CALIB`)
`IG_OVER_COST`: `MRR=0.4207`, `cost=2.1172` (shifted), `hc_err=0` (`ALWAYS_ON`: `MRR=0.4829`, `cost=9.2432`, `hc_err=7`):

| Comparison (`IG_OVER_COST` vs.) | Cohen's `d` | Rank-Biserial `r` | Raw `p` | Holm-Adjusted `p` | Significant (`α=0.05`)? |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `NO_ADDITIONAL_PROBES` | `0.1347` | `0.1705` | `0.399785` | `1.000000` | **No** |
| `RANDOM` | `-0.1159` | `-0.1429` | `0.467022` | `1.000000` | **No** |
| `FIXED_ORDER` | `0.2928` | `0.3290` | `0.115223` | `0.691338` | **No** |
| `COST_ONLY` | `0.0215` | `-0.0473` | `0.820861` | `1.000000` | **No** |
| `IG_ONLY` | `0.0200` | `0.0504` | `0.797399` | `1.000000` | **No** |
| `ALWAYS_ON` | `-0.1657` | `-0.2581` | `0.216764` | `1.000000` | **No** |

### Empirical Calibration Effect (Non-Circular Test, `N=40`)
- Under mismatched `EXPERT_PRIOR`, `ALWAYS_ON` produced **`17`** high-confidence wrong diagnoses (`p >= 0.50` on wrong cause) and `COST_ONLY` recorded **`1` entropy increase** (`h_up=1`).
- Estimating likelihoods on the independent `calib=60` split reduced `ALWAYS_ON` high-confidence wrong diagnoses **`17 → 7` (`-58.8%`)** and `IG_OVER_COST` high-confidence wrong diagnoses **`6 → 0` (`-100%`)**, at the cost of lower raw `MRR` sharpness (`0.4295 → 0.4207`).

## 3. Conclusion
No statistically significant MRR advantage for `IG_OVER_COST` exists over `RANDOM`, `FIXED_ORDER`, `COST_ONLY`, or `IG_ONLY` once circularity is removed and Holm-Bonferroni correction is applied. Cost savings vs `ALWAYS_ON` (`22.9%` of cost) are descriptive and consistent across both benchmarks.
