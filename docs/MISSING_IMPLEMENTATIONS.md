# AURA-Ops — Missing Implementations & Real Bugs (`MISSING_IMPLEMENTATIONS.md`)

> **Date:** 2026-12-25 | **Source:** Direct read-only inspection (Phase 12A)

## 1. Confirmed Bugs Found in Actual Source Code

1. **Broken Audit Chain Endpoint & Field in Frontend** (`frontend/src/services/api.js` + `frontend/src/pages/RemediationPages.jsx` vs `backend/app/api/routes/audit.py:39-45`):
   - Frontend calls `GET /api/v1/audit/verify` → backend exposes **`GET /api/v1/audit/verify-chain`** (returns `404`).
   - Frontend reads `chainStatus.valid` → backend returns **`intact`**.
   - Also requires `ADMIN` role (a `VIEWER` token clicking **Verify Chain** will receive `403`).
2. **Broken Readiness Health Check in Frontend** (`frontend/src/services/api.js` vs `backend/app/api/routes/health.py:19`):
   - Frontend defines `GET /health/ready` → backend exposes **`GET /health`** and **`GET /health/live`** (`404`).
3. **Ground-Truth Leakage / Hardcoded `rank=1` in Phase 11 Runner** (`experiments/runners/experiment_runner.py`):
   - `F02`–`F11` directly assign `rca_top_candidate = sc.ground_truth_fault` and `rca_ground_truth_rank = 1` instead of executing the Phase 6 `RcaEngine`. These cannot be used as empirical RCA accuracy results.
4. **Disconnected Behavioral Integration Hooks** (`backend/app/invariants/`):
   - `map_evaluations_to_rca_evidence()` (`rca_integration.py`) is **never called** by `RcaService`.
   - `suggest_behavioral_probes()` / `BEHAVIORAL_DIAGNOSTIC_PROBES` (`diagnostics_integration.py`) are **never registered** in `ProbeRegistry` or called by `DiagnosticsService`.
   - Zero `InvariantScheduler` exists inside `backend/app/` or `main.py`.
5. **Race Condition in Tempo E2E Poll** (`tests/observability/test_observability_e2e.py:338-346`):
   - Breaks out of the loop as soon as `len(svcs) >= 3` (`{'api-gateway', 'booking-service', 'catalog-service'}`), before `admin-service`'s span batch flushes. Fix: require `{"api-gateway", "admin-service"}.issubset(svcs)` inside the loop condition.

## 2. Missing Implementations (Priority Order)

| Priority | Gap | Current State |
| :-: | :--- | :--- |
| **P0** | **8/11 live behavioral invariants (`INV-01..05, 07, 10, 11`)** | Blocked pending approval of [READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md) |
| **P0** | **Missing `research/baselines/` (`B1–B5`) & `research/ablations/` (`A2–A7`)** | Only 7 active-observability strategies evaluated |
| **P0** | **Non-circular benchmark + empirical likelihood calibration** | `benchmark_runner.py` samples outcomes from `OutcomeLikelihoodModel` itself |
| **P1** | **Interactive login, password hashing, user table, logout & session UI** | Manual JWT paste into `localStorage` |
| **P1** | **Frontend route fixes, `diagnosticUtilities` view, React Flow graph, global filters, search/pagination** | Plain JS/JSX; zero tests/lint/typecheck |
| **P1** | **Restrict Docker host ports (`mysql-db:3307`, `8081–8084`, `8086`, `8080`, `80`) to `127.0.0.1`** | Currently bound to `0.0.0.0` / `[::]` |
| **P1** | **Live isolated fault experiments (`F02–F12`)** | Host free RAM `0.09–0.43 GB` prevents second full Compose stack |
| **P2** | **Dedicated `mysqld_exporter` & Nginx metrics exporter** | `frontend` & `mysql-db` have logs only |
| **P2** | **Standalone `POST /api/v1/remediation/evaluate-policy` route & `InvariantScheduler`** | Policy helper exists internally only |
| **P2** | **API rate limiting, `.git` init, CI/CD GitHub Actions, backup/restore drill** | Not yet implemented |
| **P3** | **Real infrastructure recovery & MTTR** | Intentionally `SIMULATION_ONLY` (separate approval required) |
| **P3** | **Widen `audit_events.outcome` beyond `varchar(16)`** | Currently uses compact strings (`INSUFF_EVID`) |
