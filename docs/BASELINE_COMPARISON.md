# AURA-Ops — Baseline Comparison (`BASELINE_COMPARISON.md`)

> **Source:** [p12e_rca_baselines_b1_to_b5.csv](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/tables/p12e_rca_baselines_b1_to_b5.csv) | **Code:** [rca_baselines.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/baselines/rca_baselines.py)  
> **Dataset:** `F02–F12` (`N=11`, `TELEMETRY_REPLAY` / `FIXTURE_BASED` / `SIMULATED`; zero label leakage; identical incidents & windows).

| Baseline | Modalities & Strategy | `Init MRR` | `Final Top-1` | `Final Top-3` | `Final MRR` | `Svc Loc` | `Cat Acc` | `Mean Probes` | `Mean Cost` | `Mean ΔH` (bits) | `Mean Lat` (ms) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`B1`** | Metrics only | `0.4993` | `0.4545` | `0.4545` | `0.4993` | — | — | `0.0` | `0.00` | `0.0000` | — |
| **`B2`** | Metrics + Logs | `0.5275` | `0.4545` | `0.5455` | `0.5275` | — | — | `0.0` | `0.00` | `0.0000` | — |
| **`B3`** | Metrics + Logs + Traces | `0.5701` | `0.4545` | `0.7273` | `0.5701` | — | — | `0.0` | `0.00` | `0.0000` | — |
| **`B4`** | Full + Fixed probe order (`k=2`) | `0.7216` | **`0.6364`** | `0.8182` | `0.7443` | — | — | `2.0` | `4.07` | `0.4494` | — |
| **`B5`** | Full + Always-on (`k=6`) | `0.7216` | **`0.6364`** | **`0.9091`** | **`0.7519`** | — | — | `6.0` | `7.59` | **`1.1920`** | — |
| **`AURA_OPS_FULL`** | Full + `IG_OVER_COST` (`k=2`) | `0.7216` | `0.5455` | `0.8182` | `0.6792` | — | — | `2.0` | **`2.10`** | `0.9660` | — |

*(See [p12e_rca_baselines_b1_to_b5.csv](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/tables/p12e_rca_baselines_b1_to_b5.csv) for full `service_loc_acc`, `category_acc`, `unknown_cause_rate`, `incorrect_attr_rate`, `mean_evidence_coverage`, and `mean_latency_ms` columns.)*

## Honest Interpretation
- Adding **Logs** (`B1→B2`: `0.4993→0.5275`), **Traces** (`B2→B3`: `0.5275→0.5701`), and **Behavioral Invariants** (`B3→B4 init`: `0.5701→0.7216`, **`+0.1515`**) steadily lifted initial MRR.
- `AURA_OPS_FULL` cut diagnostic cost to **`2.10`** (`27.7%` of `B5`, `51.6%` of `B4`) while achieving **`81.1%`** of `B5`'s entropy reduction (`0.9660` vs `1.1920` bits).
- **However**, on this small `N=11` set, `AURA_OPS_FULL` (`MRR=0.6792`) trailed `B4` (`0.7443`) and `B5` (`0.7519`) because `EXPERT_PRIOR` probes shifted a tied/near-tied candidate unfavorably on one case — a candid cost-vs-accuracy trade-off reported without tuning.
