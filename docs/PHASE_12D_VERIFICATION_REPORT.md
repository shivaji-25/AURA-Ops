# AURA-Ops — Phase 12D Verification Report (`PHASE_12D_VERIFICATION_REPORT.md`)

> **Date:** `2026-12-26` | **Run ID:** `P12D-D6A7A639` | **Config Version:** `exp-phase12d-v1.0`  
> **Status:** **COMPLETE FOR AUTHORIZED SCOPE (TIER A ZERO-LEAKAGE REPLAY + BOUNDED `F01` `LIVE_DEVELOPMENT`)** — Stopped before **Phase 12E**. Zero unapproved DB DDL/DCL, password rotations, loopback container recreations, live destructive faults, or external Git pushes performed.

---

## 1. Prerequisites & Environment Verification

- **Host resources (`2026-12-26`):** `15.69 GB` physical RAM (**`0.65 GB` free**), `30.39 GB` virtual (`4.34 GB` free), `67.23 GB` disk `C:` free, `12` CPUs, Docker Desktop ceiling `7.602 GiB`.
- **Container recovery noted honestly:** During prerequisite checks, `cinebook-auth-service` was found `Exited (143)` at `2026-12-26T06:14:23Z` (`14/15` running, causing `task-2248` `73 passed, 2 failed, 3 errors`). Restarted `cinebook-auth-service` cleanly (zero volume loss, zero rebuild), restoring **`15/15` containers `Up`**, **`8/8` Prometheus targets `up`**, and **`15`** confirmed post-run.
- **Unapproved Phase 12C gates respected:** `12C-06` (`ro_evidence_views_proposal.sql`), `12C-01` (password rotation & loopback override), and optional exporters remain unexecuted.
- **Minimal isolated Compose config:** [docker-compose.isolated-exp.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/compose/docker-compose.isolated-exp.yml) validated (`EXP_COMPOSE_RC=0`), kept stopped (`FreeRAM_GB=0.65 < 2.0`).

---

## 2. Modular Zero-Leakage Implementation Summary

- **Config & Labels:** [labels.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/labels.py), [phase12d_schema.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/phase12d_schema.py) (`extra="forbid"`), [phase12d_inputs.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/scenarios/phase12d_inputs.py).
- **Fixtures:** [telemetry_fixtures.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/fixtures/telemetry_fixtures.py) (raw Prom/Loki/Tempo/Invariant payloads; zero `ground_truth_*` keys).
- **Adapters (`experiments/adapters/`):** `telemetry_adapter.py` (`httpx.MockTransport` wrapping real Phase 4 adapters), `detection_adapter.py`, `rca_adapter.py` (`ranker-v1.1` & `ranker-v1.0`), `diagnostics_adapter.py` (`9` probes; `LIKELIHOOD_UNAVAILABLE` excluded from IG), `invariant_adapter.py` (fixed replay `now_utc` clock so `STALE` checks stay deterministic), `remediation_adapter.py` (`SIMULATION_ONLY`, binding hash + SoD).
- **Evaluators (`experiments/evaluation/`):** `ranking_evaluator.py`, `ground_truth_evaluator.py`, `latency_evaluator.py`, `evidence_validator.py`.
- **Runners (`experiments/runners/`):** `workload_runner.py` (`F01` warm-up + steady-state), `restoration_checker.py`, `experiment_runner.py` (residual `F12` line `252` & line `141` leakage removed).
- **Detailed docs:** [EXPERIMENT_RESULTS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_RESULTS.md), [EXPERIMENT_DATASET.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_DATASET.md), [FAULT_SCENARIOS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/FAULT_SCENARIOS.md), [GROUND_TRUTH_VALIDATION.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/GROUND_TRUTH_VALIDATION.md), [EXPERIMENT_SAFETY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_SAFETY.md), [EXPERIMENT_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_PLAN.md).

---

## 3. Verification Results (All Runs Reported Honestly & Separately)

| Check / Suite | Task / Tool | Exact Result | Notes |
| :--- | :--- | :--- | :--- |
| Prerequisite full suite (pre-restart) | `task-2248` | `73 passed, 2 failed, 3 errors` (`243.56s`) | All 5 issues caused solely by `cinebook-auth-service` being stopped; Loki `/health` passed! |
| Targeted Phase 12D + 12B containment | `task-2364` | **`13 passed, 0 failed` (`11.39s`, `RC=0`)** | Label-flip byte-identity, tie ranks, `UNKNOWN_CAUSE`, SoD, timeout, restoration, 9 probes |
| **Phase 12D full run (`P12D-D6A7A639`)** | `task-2364` | **`12/12` scenarios exported (`RESTORED_VERIFIED`)** | Separate `P12D-D6A7A639_live.{json,csv}` (`F01`) & `P12D-D6A7A639_replay.{json,csv}` (`F02–F12`) |
| **Complete single-shot Python suite** | **`task-2373`** | **`84 passed, 0 failed, 0 skipped` (`231.51s`, `RC=0`)** | Clean single execution incl. Loki `6h`, Tempo E2E, `/health`, 12C, 12D, `research/` |
| Frontend Vitest | `task-2394` | **`4 passed (4)` (`11.81s`, `VITEST_RC=0`)** | LoginPage, form validation, `UNKNOWN` health display |
| Frontend Vite production build | `task-2394` | **`2,874` modules (`9.86s`, `BUILD_RC=0`)** | `dist/assets/index-BsMMwY8x.js` (`624.11 kB`) |
| Isolated Compose validation | `task-2318` | **`EXP_COMPOSE_RC=0`** | Validated cleanly without starting containers |
| Post-run Docker count | `task-2394` | **`15/15` containers running** | Zero volumes removed or modified |

---

## 4. Browser UI & Observability Verification (`9276f687-1201-42b5-9ed4-76655b5a76c6`)

- **Host-verified origins:** `http://localhost:9090`, `http://127.0.0.1:8000`, `http://localhost:3000`, `http://localhost:5173` (`blocked_origins: none`).
- **Confirmed:** Prometheus `/targets` (`8/8 UP`), FastAPI Swagger `/docs` (`Authorize` button + 14 API groups, `0` console errors), Grafana `:3000` (clean login screen), AURA-Ops `:5173` (`LoginPage`, `SIMULATION_ONLY`, `HttpOnly + CSRF`, expected `401` on logged-out `/api/v1/auth/me`).
- **Host-verified latest screenshot:** `C:/Users/shivaji/.gemini/antigravity/brain/904658bf-625b-4bf8-98ae-4a4cf0db0eaf/browser_evidence/9276f687-1201-42b5-9ed4-76655b5a76c6/final_step_8.png`.
- *Limitation:* Authenticated Grafana panels and authenticated AURA-Ops dashboard views were NOT entered because no credentials were guessed/bypassed; Prometheus/Grafana datasource panels are verified via automated E2E (`test_grafana_datasources_and_dashboard_panels` `PASSED` in `task-2373`).

---

## 5. Readiness for Phase 12E

- **Ready:** Zero-leakage `P12D-D6A7A639` live & replay datasets, genuine `RcaEngine` (`v1.0` & `v1.1`), tie-aware evaluation, and **`84/84`** clean Python regression pass.
- **Still Open Before Research Claims:** Live Tier B isolated fault runs (`FreeRAM_GB < 2.0`), `12C-06` RO DB views (`INV-05` lacks `cancelled_at`), `12C-01` hardening, empirically calibrated probe likelihoods (`EXPERT_PRIOR`), Isolation Forest held-out evaluation, and `research/` `B1–B5` / `A1–A7` + non-circular generator (**Phase 12E** — pending approval).
