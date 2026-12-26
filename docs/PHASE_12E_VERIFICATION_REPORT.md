# AURA-Ops — Phase 12E Verification Report (`PHASE_12E_VERIFICATION_REPORT.md`)

> **Date:** `2026-12-26` | **Status:** **COMPLETE FOR AUTHORIZED SCOPE** — Stopped before **Phase 12F**.  
> **Primary Artifact:** [phase12e_full_evaluation.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/research/results/phase12e_full_evaluation.json) (`seed=2027`, `elapsed_ms=20,229.14`, **`15` vector SVG figures**, **`8` CSV source tables**).

---

## 1. Phase 12D Verification & Dataset Audits

| Dataset | Valid for RCA? | Records | Audit Issues |
| :--- | :---: | :-: | :--- |
| [RUN-A6592069.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/RUN-A6592069.json) *(Phase 11)* | **`False`** | `12` | Excluded by `RUN-A6592069_VALIDITY_NOTICE.json` (`11` legacy hardcoded `rank_1` warnings) |
| [P12D-D6A7A639_live.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_live.json) (`LIVE_DEVELOPMENT`) | **`True`** | `1` | `0` issues |
| [P12D-D6A7A639_replay.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_replay.json) (`REPLAY`/`FIXTURE`/`SIM`) | **`True`** | `11` | `0` issues |

---

## 2. Key Empirical Results (Reported Honestly)

- **Detection ML (`train=120` normal, held-out `test=60` incl. `10` idle-to-active):** `STATIC_THRESHOLD` (`acc=0.50`, `rec=0.0`), `ROLLING_BASELINE_2SIGMA` (`fpr=0.4333`, `104.0` FA/hr), `ORIGINAL_ZSCORE_NAIVE` (`fpr=0.3667`, `88.0` FA/hr), **`STABILIZED_ZSCORE_V1_1` (`acc=1.0`, `f1=1.0`, `fpr=0.0`)**, `ISOLATION_FOREST` (`prec=1.0`, `rec=0.6667`, `f1=0.80`, `fpr=0.0`).
- **RCA Baselines (`B1–B5` vs `AURA_OPS_FULL`, `F02–F12`, `N=11`):** `B1` (`0.4993`) → `B2` (`0.5275`) → `B3` (`0.5701`) → `B4` (`0.7443`, `cost=4.0727`) → `B5` (`0.7519`, `cost=7.5909`) vs **`AURA_OPS_FULL` (`0.6792`, `cost=2.10` — `27.7%` of `B5`)**.
- **Ablations (`A1–A7`, `F02–F12`, `N=11`):** Removing invariants (`A2`) caused the largest MRR drop (`0.6792 → 0.4974`, **`-0.1818`**). Removing progressive verification (`A4`) increased simulated false-closure rate **`0.00 → 0.50`**. Removing active observability (`A3`) slightly raised MRR (`0.7216`) on `N=11` under uncalibrated `EXPERT_PRIOR`. Removing diagnostic cost (`A7`, `IG_ONLY`) increased cost `+36.8%` (`2.10 → 2.8727`) for `MRR=0.7398`.
- **Non-Circular Active Observability (`calib=60`, held-out `test=40`, mismatched world):**
  - Historical circular Phase 12 (`phase12_evaluation.json`): Holm-Bonferroni confirmed significance ONLY vs `NO_ADDITIONAL_PROBES` (`adj_p=0.000270`); NOT sig vs `RANDOM` (`0.130665`) or `ALWAYS_ON` (`0.166236`).
  - Non-circular `EMPIRICAL_CALIB`: `IG_OVER_COST` `MRR=0.4207` (`scost=2.1172`, `hc_err=0`) vs `NONE` `0.3745` (`adj_p=1.0`), `RANDOM` `0.4668` (`adj_p=1.0`), `ALWAYS_ON` `0.4829` (`scost=9.2432`, `hc_err=7`, `adj_p=1.0`) — **zero Holm-Bonferroni significant comparisons (`α=0.05`)**.
  - Calibration vs `EXPERT_PRIOR` reduced `ALWAYS_ON` high-confidence wrong predictions **`17 → 7` (`-58.8%`)** and `IG_OVER_COST` **`6 → 0` (`-100%`)**.
- **Behavioral Invariants:** Live conclusive coverage **`1/11` (`9.09%`, `INV-06`)**; fixture HTTP-200 silent failure recall `0.0` (`INFRA_ONLY`) vs `1.0` (`INFRA+BEHAVIORAL`).
- **Remediation (`SIMULATION_ONLY`, `6` scenarios):** `false_closure_rate` **`0.50` (without verify) → `0.00` (with verify)**; SoD enforced; zero real recovery / zero real MTTR.
- **Hardware Footprint:** `15/15` Docker containers live = **`3,613.1 MiB`** (`~3.53 GiB`) inside `7.602 GiB` ceiling (`0.65 GB` host free RAM).

---

## 3. Research Figures (`15/15` Vector SVGs in `research/figures/`)

`fig01_detection_comparison.svg` through `fig15_cpu_memory_overhead.svg` + `8` CSV source files in `research/tables/`. *(PNG 300 DPI / PDF omitted because `matplotlib`/`Pillow` are not installed in `backend/.venv`.)*

---

## 4. Automated Test & Build Results

| Suite | Task | Result | Duration |
| :--- | :---: | :--- | :---: |
| Research tests (`research/tests/`) | `task-2467` | **`8 passed, 0 failed`** (`RC=0`) | `16.58s` |
| **Complete single-shot Python suite (`tests experiments/tests research/tests`)** | **`task-2473`** | **`89 passed, 0 failed, 0 skipped`** (`RC=0`) | `205.53s` |
| Frontend Vitest | `task-2491` | **`4 passed (4)`** (`VITEST_RC=0`) | `19.94s` |
| Frontend Vite production build | `task-2491` | **`2,874` modules** (`BUILD_RC=0`) | `18.56s` |

---

## 5. Readiness for Phase 12F

All research evaluation modules, baselines, ablations, statistics, figures, CSVs, and documentation (`RESEARCH_QUESTIONS.md`, `RESEARCH_METHODOLOGY.md`, `BASELINE_COMPARISON.md`, `ABLATION_STUDY.md`, `STATISTICAL_ANALYSIS.md`, `RESEARCH_LIMITATIONS.md`, `REPRODUCIBILITY.md`, `RESEARCH_NOVELTY.md`) are complete and verified. **Stopped before Phase 12F** (security hardening application, ESLint/Playwright, CI/CD GitHub Actions, ADR sign-off, backup/restore drill, and final regression).
