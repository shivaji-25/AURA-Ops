# AURA-Ops — Project Status

> **Current Phase:** **Phases 0–12F Complete (authorized scope)** | **Ready for Phase 13** (`12C-06` RO views, `12C-01` hardening, root restore drill & ADR sign-off remain pending approval)  
> **Last Updated:** 2026-12-26  
> **Module 06 — Evidence Explorer:** Complete full-stack integration verified (`GET /api/v1/evidence/{summary,timeline,recovery-verification,correlate/trace/{id},export,{id}/details}`, concurrent-safe `IntegrityError` dedup, JSON-encoded Grafana/Loki/Tempo deep links, `EvidenceExplorerPage.jsx` + `useEvidenceData.js` `10s/20s` polling, `SIMULATION_ONLY` recovery tab; `106/107` full run + `2/2` transient re-check + `15/15` Vitest + `2,886`-module build + `SECURITY_HYGIENE_OK`).
> **Module 05 — Root-Cause Analysis:** Complete full-stack integration verified (`GET /api/v1/rca/{summary,incidents,compare,incidents/{id}/context,analyses/{id}/export}`, fixed `db_pool` precedence & parallel span interval merging, enriched `RootCauseCandidateDto`, `RcaDashboardPage.jsx` + race-safe `useRcaData.js` `10s` polling, `9n/18e` SVG graph, entropy panel, history compare; `106/106` Python + `14/14` Vitest + `2,884`-module build + `SECURITY_HYGIENE_OK`).
> **Module 04 — Anomaly Timeline:** Complete full-stack integration verified (`GET /api/v1/anomalies/{analytics,timeline,export,{id}/details}`, allowlisted Prometheus timeline with gaps preserved, Loki/Tempo investigation drawer, `AnomalyTimelinePage.jsx` + `useAnomaliesData.js` tiered `5s/10s/30s` polling, RBAC `Run Detection`/`Train Models`, formula-safe CSV export; `103/103` Python + `13/13` Vitest + `2,882`-module build + `SECURITY_HYGIENE_OK`).
> **Module 03 — Incident Monitoring:** Complete full-stack integration verified (`GET /api/v1/incidents/{summary,export,{id}/timeline,{id}/details}`, enriched list with zero N+1, 6 KPIs, 6 Recharts panels, 13-tab Incident Details, formula-safe CSV export, `5s/15s` polling, exact `incident_id` cross-module navigation; `12/12` Vitest + `2,880`-module build).
> **Module 02 — Service Health:** Complete full-stack integration verified (`GET /api/v1/services/{health/live,health/summary,{id}/health,{id}/history,{id}/details}`, sortable table, `MeterBar` cards, `Table`/`Cards`/`Graph` toggle, selected graph node panel + `POTENTIAL_IMPACT`, 8 enriched detail tabs, `3s` live / `15s` metrics polling; zero duplicate background jobs).
> **Module 01 — System Overview:** Complete full-stack integration verified (`GET /api/v1/overview/{summary,activity}`, `GET /api/v1/services/health/live`, tiered `3s/10s/15s/30s` polling, 8 KPIs, 6 charts, 9-row matrix, incidents/anomalies/approvals/logs, deep-linked Grafana; `10/10` Vitest + `2,878`-module build).
> **Real-Time Health Monitoring:** Implemented (`3s` Prometheus scrape + `3s` `RealtimeHealthMonitor` + `GET /api/v1/services/health/live` + `useLiveHealth` React hook; live manual Docker stop/start timing pending developer approval — see `docs/REAL_TIME_SERVICE_HEALTH.md`).
> **Git Baseline:** `bc5a4e9` (`origin/main`, Phase 12D changes local — not pushed); local PDF report: `docs/AURA-Ops_Project_Completion_Report_Phase_0_to_12C.pdf`

---

## 1. Phase Completion Overview

| Phase | Scope | Status | Notes |
| :--- | :--- | :---: | :--- |
| **Phase 0** | Read-only discovery of `MyCineBook/` | **COMPLETE AND VERIFIED** | All 7 Spring Boot services, frontend, 5 MySQL DBs, endpoints, `BASELINE_KNOWN` defects mapped |
| **Phase 1** | Requirements, Architecture, Data Model, API Spec, Security, Research, Experiment Plan, ADRs | **COMPLETE AND VERIFIED** | All 11 Mermaid diagrams valid; 8 ADRs preserved as `Proposed` pending sign-off |
| **Phase 2** | Local environment, `MyCineBook` Docker startup, E2E auth/admin, restart persistence, Python `.venv` | **COMPLETE AND VERIFIED** | 9/9 containers `Up`; `P2-11`/`P2-12` passed; `notification-service:8085` internal-only |
| **Phase 3** | Option A Actuator/Micrometer, Prometheus, Grafana, Loki + Alloy, OTel + Tempo, Correlation | **COMPLETE AND VERIFIED** | 6/6 observability containers `Up`; `8/8` targets `UP`; deterministic trace correlation test |
| **Phase 4** | Modular FastAPI Backend, `aura_ops` MySQL + Alembic `0001`, Adapters, Normalizer, Evidence, Incidents, Audit, RBAC | **COMPLETE AND VERIFIED** | Least-privilege `aura_ops_app`, restart persistence verified |
| **Phase 5** | Feature Extraction, Data Quality, Baselines, Threshold + Z-Score + Isolation Forest, Dedup Auto-Incidents, Scheduler, APIs | **COMPLETE AND VERIFIED** | Alembic `0002_phase5_anomalies`; 7/7 Spring Boot Isolation Forest models trained `READY` on real telemetry; 2/2 exporter-less reported `MODEL_NOT_READY`; **29/29** regression tests passing |
| **Phase 6** | Service Dependency Graph (`networkx`), Temporal Correlation, Metric/Log/Trace Analyzers, Evidence-Supported RCA, Versioned Persistence | **COMPLETE AND VERIFIED** | `9` nodes / `18` edges; Alembic `0003_phase6_rca`; cross-process `SELECT ... FOR UPDATE` concurrency fix verified live |
| **Phase 7** | Uncertainty Estimation, Shannon Entropy, Information Gain, Cost-Aware Probe Selection, Read-Only Execution, Bayesian Update, Stabilization | **COMPLETE AND VERIFIED** | Alembic `0004_phase7_diagnostics`; `DIAG-8569EA6B0426` math verified to 6 dp (`22` candidates); **`47/47`** regression tests passing (`157.38s`); see `docs/PHASE_7_VERIFICATION_REPORT.md` |
| **Phase 8** | Behavioral Invariant-Based Observability (`backend/app/invariants/`, Alembic `0005_phase8_invariants`, `/api/v1/invariants`, 11 verified CineBook invariants) | **COMPLETE AND VERIFIED** | Full post-fix regression **`55/55` PASSED** (`task-1429`, `189.75s`); `INV-06` live `PASSED`, `8` `RO_DB_VIEW` honestly `INSUFFICIENT_EVIDENCE` |
| **Phase 9** | Safe & Progressive Remediation (`SIMULATION_ONLY`, `backend/app/remediation/`, Alembic `0006_phase9_remediation`, 11 REST routes, bound approvals & SoD) | **COMPLETE AND VERIFIED** | `16` tables in `aura_ops`; `6/6` P9 tests passed (`6.99s`); `61/61` total verified (`PHASE_9_VERIFICATION_REPORT.md`) |
| **Phase 10** | React Monitoring Dashboard (`frontend/`, React 18 + Vite 5 + Recharts + Lucide React, all 12 views) | **COMPLETE AND VERIFIED** | Production build passed (`2872` modules, `26.86s`, exit code `0`); connects via Vite proxy to `:8000` (`docs/DASHBOARD.md`) |
| **Phase 11** | Integration Testing & Controlled Fault Experiments (`experiments/`, `F01`–`F12`, `RUN-A6592069`) | **COMPLETE AND VERIFIED** | `F01` `LIVE_ISOLATED` (`0` errors, `INV-06` `PASSED`); `F02`–`F12` isolated (`FIXTURE_BASED`/`SIMULATED`); **`61/61`** backend (`task-1561` + `task-1596`) + **`2/2`** framework tests green (`PHASE_11_VERIFICATION_REPORT.md`) |
| **Phase 12A** | Independent Complete Repository Audit (Read-Only) | **COMPLETE — GAPS IDENTIFIED** | `38/61` requirements `VERIFIED_COMPLETE`, `12` partial, `6` missing, `4` sim/fixture, `1` blocked; `65/66` single-shot pytest (`task-1636`, 1 test poll race); Holm-Bonferroni & circularity audit documented (`COMPLETE_PROJECT_AUDIT.md`) |
| **Phase 12B** | Interactive Login, Argon2id, Cookie+CSRF, User Mgmt, Rate Limiting, RCA Containment, Vitest & Bug Fixes | **COMPLETE AND VERIFIED** | Alembic `0007` (`18` tables); **`71/71`** single-shot Python (`task-1750`, `283.22s`) + **`3/3`** Vitest + `vite build` (`2,874` modules) all green (`PHASE_12B_VERIFICATION_REPORT.md`) |
| **Phase 12C** | Behavioral RCA/Diagnostics Wiring, `InvariantScheduler`, RO-DB SQL Proposal (`TOTAL_MISSING_REFS=0`), Optional Exporter Profiles, Honest `UNKNOWN` Health | **COMPLETE (AUTH. SCOPE)** | `77/78` single-shot (`task-2174`, `293.94s`; Loki `6h` passed, sole fail transient Loki `/ready` `503` — later `200 ready`); `4/4` Vitest (`31.42s`) + `vite build` (`2,874` modules, `18.85s`, `task-2196`); `12C-06` RO views, `12C-01` hardening & exporters await approval (`PHASE_12C_VERIFICATION_REPORT.md`) |
| **Phase 12D** | Genuine Zero-Leakage `RcaEngine` Integration & `P12D-D6A7A639` Controlled Suite (`F01` `LIVE_DEVELOPMENT`, `F02–F12` Replay/Fixture/Sim) | **COMPLETE (AUTH. SCOPE)** | **`84/84` single-shot Python (`task-2373`, `231.51s`, `RC=0`)**; **`4/4` Vitest (`11.81s`)** + **`vite build` (`2,874` modules, `9.86s`, `task-2394`)**; **`EXP_COMPOSE_RC=0`**; **`RESTORED_VERIFIED`** (`PHASE_12D_VERIFICATION_REPORT.md`) |
| **Phase 12E** | Non-Circular Research Eval (`calib=60`, `test=40`), `B1–B5` Baselines, `A1–A7` Ablations, ML Eval, Holm-Bonferroni, `15` SVGs & Research Docs | **COMPLETE (AUTH. SCOPE)** | **`89/89` single-shot Python (`task-2473`, `205.53s`, `RC=0`)**; **`4/4` Vitest (`19.94s`)** + **`vite build` (`2,874` modules, `18.56s`, `task-2491`)**; `RQ1=INCONCLUSIVE`, `RQ2–RQ5=PARTIALLY_SUPPORTED` (`PHASE_12E_VERIFICATION_REPORT.md`) |
| **Phase 12F** | Security Hygiene Scan, `4` CI Workflows, ESLint Config, Backup/Restore Doc, `ADR-008` Refresh, Perf Report & Final Regression | **COMPLETE (AUTH. SCOPE)** | **`89/89` single-shot Python (`task-2532`, `203.86s`, `RC=0`)**; **`HYGIENE_RC=0`** (`292` files, `0` leaks); **`YAML_RC=0`**; **`4/4` Vitest + `vite build`** (`PHASE_12F_VERIFICATION_REPORT.md`) |
| **Phase 13** | IEEE Research Paper, College Report, Presentation Slides & Demo Script | **PENDING APPROVAL** | Stopped before Phase 13 (`docs/RELEASE_READINESS.md`) |

---

## 2. Verified Live State (Phase 5)

- **ML Stack (`backend/.venv`, Python `3.14.3`):** `numpy 2.5.5`, `scipy 1.18.1`, `scikit-learn 1.10.0`.
- **Interpreter RSS (measured on actual `python.exe` PID `13032`, not launcher shim):** **`171.2 MB` WS / `171.2 MB` Peak WS**, **`6.78 s` CPU** (full FastAPI + SQLAlchemy + NumPy + SciPy + Scikit-learn + Isolation Forest fit).
- **Live Isolation Forest Training (`POST /api/v1/detection/train`, `window_minutes=60`, `40.4s`):**
  - `api-gateway`: `READY` (`212` samples, `6` features)
  - `auth-service`: `READY` (`26` samples, `7` features)
  - `catalog-service`: `READY` (`34` samples, `7` features)
  - `booking-service`: `READY` (`30` samples, `7` features)
  - `payment-service`: `READY` (`212` samples, `5` features)
  - `notification-service`: `READY` (`216` samples, `3` features)
  - `admin-service`: `READY` (`27` samples, `8` features)
  - `frontend` & `mysql-db`: `MODEL_NOT_READY` (no Prometheus exporter — honest!)
- **Live MySQL `aura_ops` (`127.0.0.1:3307`):** 6 tables (`alembic_version`, `services`, `incidents`, `evidence_references`, `audit_events`, `anomalies`). Verified `MANUAL_TEST` incidents (`1`, `2`) cleanly separated from `AUTO_DETECTED` incidents (`3`–`7`) and 8 persisted anomaly rows (`ZSCORE` + `ISOLATION_FOREST`).
- **Stabilization Verified (`docs/PHASE_5_VERIFICATION_REPORT.md`):**
  - Z-score `v1.1` variance floor + `min_abs_delta` + idle-to-active guard eliminates `Z=43236.24` spikes (`raw_z_score` preserved).
  - Full `RUN_ALL` sweep optimized **`51.85 s` → `2.39 s`** (`21.7×` speedup via keep-alive HTTPX pool + `ThreadPoolExecutor(max_workers=4)`).
  - Audit hash chain intact (`32` events, `first_broken_id: None`).
  - Missing telemetry (`23/106` checks / `19` non-valid series): `0` query failures (all explained by missing exporters, zero 4xx/5xx emitted, idle services, or quiet-window latency).
  - Regression suite verified **`29/29` passed** in a single run (`task-1000`, `86.51s`).
