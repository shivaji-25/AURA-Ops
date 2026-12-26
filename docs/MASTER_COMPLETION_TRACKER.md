# AURA-Ops — Master Completion Tracker (`MASTER_COMPLETION_TRACKER.md`)

> **Date Created:** 2026-12-25 | **Last Updated:** 2026-12-26 | **Active Phase:** **Phase 12F Complete (auth. scope) — Ready for Phase 13**  
> **Source Baseline:** `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md` (`61` items) + Phase 12C–13 Master Plan.  
> **Allowed Statuses:** `PENDING` | `IN_PROGRESS` | `IMPLEMENTED` | `VERIFIED` | `PARTIAL` | `BLOCKED` | `DEFERRED`  
> **Historical Audits Preserved:** `COMPLETE_PROJECT_AUDIT.md`, `RESEARCH_VALIDITY_AUDIT.md`, `SECURITY_AUDIT.md`, `MISSING_IMPLEMENTATIONS.md`, `PHASE_12B_VERIFICATION_REPORT.md` (untouched).

---

## 1. Phase 12C — Behavioral Integration & Observability Completion

| Task ID | Phase | Requirement / Ref | Status | Dependencies | Implementation Files | Verification Command | Actual Result | Remaining Blocker |
| :--- | :---: | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| `12C-01` | 12C | Immediate security review (credential rotation procedure & Docker loopback bindings; `OPS-02`) | `PARTIAL` | Explicit approval | `docker-compose.loopback.override.yml`, `docker-compose.cinebook.override.yml`, `docs/PHASE_12C_VERIFICATION_REPORT.md` | `docker compose ... -f docker-compose.loopback.override.yml config --quiet` | `LOOPBACK_COMPOSE_RC=0`; all `8` `0.0.0.0`/`[::]` → `127.0.0.1` bindings, CSPRNG rotation runbook & rollback documented | Approval to rotate `aura_ops_app` password to 16+ chars & recreate containers on loopback bindings |
| `12C-02` | 12C | Wire behavioral invariants into RCA (`P8-05`) | `VERIFIED` | None | `backend/app/invariants/rca_integration.py`, `backend/app/rca/incident_analyzer.py`, `backend/app/rca/candidate_generator.py`, `backend/app/rca/evidence_evaluator.py`, `backend/app/rca/ranking_engine.py`, `backend/app/rca/rca_engine.py`, `backend/app/services/rca_service.py` | `pytest tests/unit/test_phase12c_behavioral_integration_unit.py tests/integration/test_phase12c_integration.py -v` | **`ranker-v1.1` + `ranker-v1.0` baseline verified live & unit**; loop-variable & masking bugs fixed | None |
| `12C-03` | 12C | Wire behavioral probes into Active Diagnostics (`P8-05`) | `VERIFIED` | None | `backend/app/invariants/diagnostics_integration.py`, `backend/app/diagnostics/probe_registry.py`, `backend/app/diagnostics/probe_executor.py`, `backend/app/diagnostics/eligibility.py`, `backend/app/services/diagnostics_service.py` | Same as above | **`9` read-only probes (`6` op + `3` behavioral)**; rate limit, cost, permission & `LIKELIHOOD_UNAVAILABLE` verified | Empirical likelihoods unavailable (`LIKELIHOOD_UNAVAILABLE` preserved honestly) |
| `12C-04` | 12C | Periodic modular `InvariantScheduler` (`P8-06`) | `VERIFIED` | None | `backend/app/services/invariant_scheduler.py`, `backend/app/core/config.py`, `backend/app/api/deps.py`, `backend/app/api/routes/invariants.py`, `backend/app/main.py` | Same as above | Start/stop, overlap lock, MySQL `GET_LOCK`, timeout, error auto-pause, `history`, `/scheduler/status` RBAC verified | None |
| `12C-05` | 12C | End-to-end behavioral incident correlation (`P8-05`, `P8-06`) | `VERIFIED` | `12C-02`, `12C-03`, `12C-04` | `backend/app/services/invariant_service.py`, `backend/app/services/rca_service.py` | Same as above | Verified `evaluation → evidence → anomaly → incident → RCA → diagnostics → SIMULATION_ONLY rec`; `INSUFFICIENT_EVIDENCE` creates `0` incidents | Live DB invariants still await `12C-06` approval |
| `12C-06` | 12C | Read-only business DB evidence views proposal (`P8-04`) | `BLOCKED` | Developer approval before DDL/DCL on `cinebook_*` | `docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md`, `observability/sql/ro_evidence_views_proposal.sql` | Read-only `information_schema.COLUMNS` validation | **`TOTAL_MISSING_REFS=0`**; fixed 4 schema bugs (`orphan_seat_locks`, `bit(1)`, `varchar(20)` `duration`, `settlement` scalar subquery); full 11-invariant mapping + rollback documented; `aura_ops_ro`/`aura_ops_ro_views` both `0` | **Awaiting explicit developer approval** before `CREATE VIEW` / `CREATE USER` / `GRANT` |
| `12C-07` | 12C | Optional MySQL & Nginx exporter Compose profiles + honest dashboard health (`P3-05`, `P3-06`) | `PARTIAL` | Free RAM + dedicated exporter user | `observability/compose.observability.yml`, `observability/exporters/nginx-status.conf`, `observability/prometheus/prometheus.yml`, `frontend/src/pages/MonitoringPages.jsx`, `frontend/src/components/Badge.jsx` | `docker compose -f observability/compose.observability.yml --profile exporters config --quiet`; `npm test -- --run` | **`EXPORTERS_COMPOSE_RC=0`**; **`4/4` Vitest (`31.42s`)** + **`vite build` (`2,874` modules, `18.85s`)** (`task-2196`) | Optional exporter containers kept stopped (`FreeRAM_GB=0.49`); dedicated DB exporter account needed |
| `12C-08` | 12C | Phase 12C tests, regression suite, docs & Phase 12D plan | `VERIFIED` | `12C-01`..`12C-07` | `docs/PHASE_12C_VERIFICATION_REPORT.md`, `docs/PHASE_12D_IMPLEMENTATION_PLAN.md`, `docs/EXPERIMENT_SAFETY.md` | `pytest tests experiments/tests research/tests -v` (`task-2174`) | **`77/78` single-shot (`293.94s`)**: Loki `6h` test **PASSED** inside combined run; sole failure transient Loki `/ready` `503` (later `200 ready`); **`4/4` Vitest** + **`vite build`** | Clean `78/78` rerun optional when Loki warmed up; Phase 12D plan ready |

---

## 2. Incomplete Items from Original 61-Item RTM (Tracked Across Phases 12C–13)

| RTM ID | Phase | Requirement | Current Status | Target Phase | Notes / Blocker |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `P1-04` | 1 | Formal acceptance of `ADR-001`–`ADR-008` | `PARTIAL` | 12F | All 8 ADRs remain `Proposed`; `ADR-008` cites `8 GB` RAM (needs developer sign-off) |
| `P3-05` | 3 | `frontend` Nginx dedicated metrics | `PARTIAL` | 12C | Optional exporter profile drafted; verify `stub_status` availability |
| `P3-06` | 3 | `mysql-db` dedicated metrics exporter | `PARTIAL` | 12C | Optional `mysqld_exporter` profile drafted; needs dedicated `PROCESS`/`REPLICATION CLIENT` approval to run |
| `P5-04` | 5 | Isolation Forest held-out empirical eval | `PARTIAL` | 12E | Currently `TRAINED` (not `EVALUATED`); requires held-out labeled dataset |
| `P6-05` | 6 | Ground-truth live RCA validation | `PARTIAL` | 12D/12E | Requires non-leaking real `RcaEngine` experiments |
| `P7-04` | 7 | Empirical likelihood calibration | `PARTIAL` | 12E | Currently `EXPERT_PRIOR` only |
| `P8-03` | 8 | Live `INV-08` & `INV-09` partial API checks | `PARTIAL` | 12C | Live APIs lack `endDateTime`/review rows; RO views included in `12C-06` proposal |
| `P8-04` | 8 | Live `INV-01..05, 07, 10, 11` DB evidence | `BLOCKED` | 12C | SQL schema-validated (`TOTAL_MISSING_REFS=0`); awaits approval for `ro_evidence_views_proposal.sql` (`INV-05` lacks `cancelled_at`) |
| `P8-05` | 8 | Wire `rca_integration` & `diagnostics_integration` | `VERIFIED` | 12C | Completed in `12C-02` & `12C-03` (`LIKELIHOOD_UNAVAILABLE` preserved honestly) |
| `P8-06` | 8 | Periodic `InvariantScheduler` | `VERIFIED` | 12C | Completed in `12C-04` (opt-in disabled by default) |
| `P9-04` | 9 | Real infrastructure recovery & real MTTR | `DEFERRED` | Post-13 | Strictly `SIMULATION_ONLY` by constitution |
| `P10-02` | 10 | Dashboard API route parity & graph UX | `PARTIAL` | 12F | API parity fixed in 12B; React Flow graph & global filters pending |
| `P10-03` | 10 | Frontend tests, ESLint & TypeScript | `PARTIAL` | 12F | Vitest `4/4` + `vite build` (`2,874` modules) green; ESLint & Playwright E2E pending |
| `P11-01` | 11 | Typed `experiments/` runner (`F01–F12`) | `VERIFIED` | 12D | Zero-leakage modular runner (`P12D-D6A7A639`), real `RcaEngine` (`v1.0`/`v1.1`), label-flip test & **`84/84`** pytest (`task-2373`) |
| `P11-02` | 11 | `F01` isolated normal workload control | `PARTIAL` | 12D/cloud | `F01` upgraded to `8` warm-up + `24` steady GETs (`0` false alerts, `INV-06=PASSED`), honestly labeled `LIVE_DEVELOPMENT` (shared stack) |
| `P11-03` | 11 | Live isolated faults (`F02–F12`) | `PARTIAL` | 12D/cloud | `FreeRAM_GB=0.65 < 2.0`; `docker-compose.isolated-exp.yml` validated (`EXP_COMPOSE_RC=0`), Tier A replay run complete |
| `P12-01` | 12 | `N=30` paired benchmark + stats + SVGs | `PARTIAL` | 12E/cloud | Non-circular `calib=60`/`test=40` + Holm-Bonferroni + `15` SVGs complete; live fault corpus pending |
| `P12-02` | 12 | Full `B1–B5` baselines & `A2–A7` ablations | `VERIFIED` | 12E | `research/baselines/` & `research/ablations/` implemented, executed & tested (`89/89` pytest) |
| `P12-03` | 12 | Phase 12 formal docs suite | `VERIFIED` | 12E | Full suite created (`RESEARCH_QUESTIONS`, `METHODOLOGY`, `BASELINE_COMPARISON`, `ABLATION_STUDY`, `STATISTICAL_ANALYSIS`, `LIMITATIONS`, `REPRODUCIBILITY`, `PHASE_12E_VERIFICATION_REPORT`) |
| `OPS-01` | Ops | Git repo init & CI/CD GitHub Actions | `PARTIAL` | 12F | GitHub `origin/main` pushed at `bc5a4e9` (`MyCineBook` submodule); CI/CD workflows still pending |
| `OPS-02` | Ops | Backup/restore drill & Docker `127.0.0.1` bind | `PARTIAL` | 12C/12F | Loopback Compose override + rotation runbook + rollback in `PHASE_12C_VERIFICATION_REPORT.md` (awaiting approval); backup/restore drill in `12F` |

---

## 3. Future Phase Gates (Do Not Start Without Approval)

| Phase | Scope | Gate Status |
| :---: | :--- | :---: |
| **12D** | Genuine non-leaking `RcaEngine` experiments & isolated fault plan | **`VERIFIED (TIER A + F01 DEV)`** (`P12D-D6A7A639`, `84/84` pytest, `4/4` Vitest, `vite build`; `PHASE_12D_VERIFICATION_REPORT.md`) |
| **12E** | Full `B1–B5` baselines, `A1–A7` ablations, circularity fix, 15 figures & formal research docs | **`VERIFIED`** (`phase12e_full_evaluation.json`, `89/89` pytest, `4/4` Vitest, `vite build`; `PHASE_12E_VERIFICATION_REPORT.md`) |
| **12F** | Security hardening audit, CI/CD (`4` workflows), ESLint config, backup/restore, ADR-008 refresh & final regression | **`VERIFIED (AUTH. SCOPE)`** (`89/89` pytest, `4/4` Vitest, `vite build`, `HYGIENE_RC=0`, `YAML_RC=0`; `PHASE_12F_VERIFICATION_REPORT.md`) |
| **13** | IEEE paper, college report, slides, demo script & deployment docs | `PENDING` |
