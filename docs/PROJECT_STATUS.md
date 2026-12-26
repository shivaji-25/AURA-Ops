# AURA-Ops — Project Status

> **Current Phase:** **Phases 0–12C Complete (authorized scope)** | **Ready for Phase 12D approval** (`12C-06` RO DB views & `12C-01` hardening await explicit approval)  
> **Last Updated:** 2026-12-25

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
| **Phase 12C** | Behavioral RCA/Diagnostics Wiring, `InvariantScheduler`, RO-DB SQL Proposal, Optional Exporter Profiles, Honest `UNKNOWN` Health | **COMPLETE (AUTH. SCOPE)** | `77/78` single-shot (`task-2079`, `198.67s`) + `1/1` fixed Loki window rerun (`task-2088`, `2.95s`); `4/4` Vitest + `vite build` (`2,874` modules); `12C-06` RO views & `12C-01` rotation await approval (`PHASE_12C_VERIFICATION_REPORT.md`) |
| **Phase 12D–12F** | Non-Leaking Live Faults, Full Baselines/Ablations, Security Hardening & Final Regression | **PENDING APPROVAL** | Stopped before Phase 12D (`docs/MASTER_COMPLETION_TRACKER.md`) |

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
