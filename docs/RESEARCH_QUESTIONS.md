# AURA-Ops — Research Questions & Evidence Assessment (`RESEARCH_QUESTIONS.md`)

> **Date:** `2026-12-26` | **Evaluation Artifact:** [phase12e_full_evaluation.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/results/phase12e_full_evaluation.json)  
> **Classification Scale:** `SUPPORTED` | `PARTIALLY_SUPPORTED` | `UNSUPPORTED` | `INCONCLUSIVE`  
> **Honesty Rule:** Classifications strictly reflect measured data with Holm-Bonferroni correction and explicitly separate live, replay, fixture, and synthetic evidence.

---

## Summary Table

| RQ | Question | Verdict | Primary Evidence |
| :-: | :--- | :---: | :--- |
| **`RQ1`** | Does uncertainty-guided active observability improve RCA accuracy? | **`INCONCLUSIVE`** | Circular historical Phase 12 (`adj_p=0.000270` vs `NONE` only; not sig vs `RANDOM`/`FIXED`/`COST`/`IG`). Non-circular mismatched world (`test=40`, `EMPIRICAL_CALIB`): `IG_OVER_COST` `MRR=0.4207` vs `NONE` `0.3745` (`adj_p=1.0`), `RANDOM` `0.4668` (`adj_p=1.0`). |
| **`RQ2`** | Does EIG per unit cost reduce diagnostic overhead? | **`PARTIALLY_SUPPORTED`** | `IG_OVER_COST` used **`22.9%`–`27.7%`** of `ALWAYS_ON`/`B5` cost (`2.1172` vs `9.2432` shifted cost; `2.10` vs `7.5909` on `F02–F12`), and cut `ALWAYS_ON` high-confidence wrong diagnoses (`0` vs `7` empirical, `6` vs `17` expert). Live multi-node overhead not yet measured. |
| **`RQ3`** | Can behavioral invariants detect HTTP-200 business failures missed by infra monitoring? | **`PARTIALLY_SUPPORTED`** | On fixture HTTP-200 benchmark (`n=10`), `INFRA_ONLY` recall=`0.0` vs `INFRA+BEHAVIORAL` recall=`1.0`; removing invariants (`A2`) dropped `F02–F12` MRR `0.6792 → 0.4974` (`-0.1818`). **Live DB coverage remains `1/11` (`9.09%`)** pending `12C-06` RO DB view approval. |
| **`RQ4`** | Does progressive recovery verification reduce incorrectly accepted simulated recoveries? | **`PARTIALLY_SUPPORTED`** | In `SIMULATION_ONLY` evaluation (`6` `SimulationScenario` outcomes), `false_closure_rate` dropped **`0.50 → 0.00`**, with SoD blocking self-approval (`True`). Real infrastructure verification remains deferred. |
| **`RQ5`** | Can AURA-Ops operate efficiently on a resource-constrained local laptop? | **`PARTIALLY_SUPPORTED`** | All `15/15` containers run within **`3,613.1 MiB` (~`3.53 GiB`)** inside `7.602 GiB` Docker cap; `F01` baseline `0` false alerts; diagnostic selection `< 1 ms` in-memory. However, free host RAM is tight (`0.65 GB`), preventing duplicate isolated stacks. |

---

## Detailed Assessments

- **RQ1 — Hypothesis:** `IG_OVER_COST` outperforms `NONE`, `RANDOM`, `FIXED_ORDER`, `COST_ONLY`, and `IG_ONLY` in post-diagnosis MRR under fixed probe budgets. **Finding:** Only supported inside the circular synthetic benchmark vs `NONE` (`adj_p=0.000270`). Under deliberate world-model mismatch (`EMPIRICAL_CALIB`, `calib=60`, `test=40`), **zero** pairwise comparisons survive Holm-Bonferroni (`m=6, α=0.05`). On `F02–F12` (`N=11`), `A3_NO_ACTIVE_OBS` (`MRR=0.7216`) actually exceeded `A1_COMPLETE` (`0.6792`). **Conclusion:** **`INCONCLUSIVE`** — requires empirically calibrated likelihoods from real isolated fault corpora.
- **RQ2 — Hypothesis:** `IG_OVER_COST` achieves substantially lower telemetry/probe cost than `ALWAYS_ON`/`B5`. **Finding:** Confirmed in both historical (`2.10` vs `8.70`, `24.1%`) and non-circular (`2.1172` vs `9.2432`, `22.9%`) evaluations, and vs `B4` (`2.10` vs `4.0727`, `51.6%`). **Conclusion:** **`PARTIALLY_SUPPORTED`** (cost model verified; live multi-node bandwidth/CPU savings remain unmeasured).
- **RQ3 — Hypothesis:** Declarative behavioral invariants catch silent HTTP-200 failures missed by operational monitoring. **Finding:** Confirmed on `F10`/`F11` (`ranker-v1.0 → v1.1`: `4.5→1.5`, `5.0→1.0`) and fixture benchmark (`recall 0.0→1.0`). **Limitation:** `10/11` invariants stay `INSUFFICIENT_EVIDENCE` live without approved RO DB views (`INV-05` also lacks `cancelled_at`). **Conclusion:** **`PARTIALLY_SUPPORTED`**.
- **RQ4 — Hypothesis:** Progressive verification prevents falsely closing incomplete recoveries. **Finding:** `A4_NO_PROGRESSIVE_VERIFY` falsely closed `3/6` (`0.50`) simulated states; `A1` falsely closed `0/6` (`0.00`). **Limitation:** Strictly `SIMULATION_ONLY`; zero real recovery or MTTR claimed. **Conclusion:** **`PARTIALLY_SUPPORTED`**.
- **RQ5 — Hypothesis:** Local 16 GB Windows 11 host runs MyCineBook + Observability + AURA-Ops reliably. **Finding:** Confirmed (`3,613.1 MiB` total Docker RSS, `8/8` targets `up`, `0` false alerts in `F01`). **Limitation:** Free RAM `0.65 GB` precludes a second isolated Docker stack. **Conclusion:** **`PARTIALLY_SUPPORTED`**.
