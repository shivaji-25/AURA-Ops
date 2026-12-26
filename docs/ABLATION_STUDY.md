# AURA-Ops — Ablation Study (`ABLATION_STUDY.md`)

> **Source:** [p12e_ablation_a1_to_a7.csv](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/tables/p12e_ablation_a1_to_a7.csv) | **Code:** [ablation_runner.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/ablations/ablation_runner.py)  
> **Safety Note:** All ablations run exclusively inside isolated research code; operational auth, approval, verification, and `SIMULATION_ONLY` controls are never weakened.

| Ablation | Single Component Removed | `Top-1` | `MRR` | `ΔMRR vs A1` | `Mean Cost` | `Sim False-Closure Rate` | Key Takeaway |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`A1_COMPLETE`** | *(None — Full AURA-Ops)* | `0.5455` | `0.6792` | `0.0000` | `2.10` | **`0.00`** | Balanced baseline across cost & safety |
| **`A2_NO_INVARIANTS`** | Behavioral invariants | **`0.3636`** | **`0.4974`** | **`-0.1818`** | `2.10` | `0.00` | **Largest MRR drop** — HTTP-200 failures missed |
| **`A3_NO_ACTIVE_OBS`** | Active probe selection | `0.5455` | **`0.7216`** | **`+0.0424`** | `0.00` | `0.00` | Honest negative result: uncalibrated `EXPERT_PRIOR` probes hurt `MRR` slightly on `N=11` |
| **`A4_NO_PROGRESSIVE_VERIFY`** | Progressive recovery verification | `0.5455` | `0.6792` | `0.0000` | `2.10` | **`0.50`** | **Safety regression:** `3/6` failed/partial/inconclusive sims falsely closed |
| **`A5_NO_DEP_GRAPH`** | Service dependency graph | `0.5455` | `0.6652` | `-0.0140` | `1.67` | `0.00` | Modest drop (limits downstream attribution) |
| **`A6_NO_TEMPORAL_CORR`** | Temporal correlation (`ONLINE`/weights) | `0.5455` | `0.6792` | `0.0000` | `2.10` | `0.00` | No delta on short aligned replay windows (needs multi-incident lag corpus) |
| **`A7_NO_DIAG_COST`** | Cost denominator (`IG_ONLY`) | `0.6364` | `0.7398` | `+0.0606` | **`2.87`** | `0.00` | `+0.0606` MRR at **`+36.8%` higher cost** (`2.87` vs `2.10`) |
