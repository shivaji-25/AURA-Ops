# System Overview Verification Report (`SYSTEM_OVERVIEW_VERIFICATION.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 01 — System Overview + shared real-time health monitoring

## 1. Automated Verification Results (Single-Run Outputs)

| Suite | Command | Result |
| :--- | :--- | :--- |
| Full Python regression | `.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v` | **`114 passed, 10 failed, 1 warning in 319.15s`** |
| Python unit + `test_health.py` | Included above (`test_overview_module.py`, `test_realtime_health_monitor.py`, `test_module01_system_overview.py`, `test_module02_service_health.py`, etc.) | **All passed** |
| Frontend Vitest | `npm test -- --run` | **`10 passed (10)` in `1.63s`** (`Duration: 21.01s`) |
| Frontend Production Build | `npm run build` | **`2,878` modules built in `15.15s` (`exit 0`)** |

### Exact Root Causes of the 10 Non-Passing Live Tests (Zero regressions from Module 01)
1. **6 integration tests** (`test_phase4_integration`, `test_phase6_integration`, `test_phase7_integration`, `test_phase8_integration`, `test_phase9_integration`, `test_phase12c_integration`): failed on pre-existing immutable `audit_events` hash-chain fork at **`audit_id = 547 / 548`** (`actor=shivaji`, `event_type=INVARIANT_EVALUATED`, both chaining from `prev_hash = f4aa5abe8d...`). `aura_ops_app` has append-only `SELECT, INSERT` grants on `audit_events`, so historical rows were left untouched.
2. **4 observability E2E tests** (`test_cinebook_rbac_and_admin_dashboard`, `test_internal_actuator_health_and_prometheus_endpoints`, `test_prometheus_targets_up_and_metric_counter_increments`, `test_tempo_distributed_trace_and_log_correlation`): failed because 3 CineBook containers (`booking-service`, `notification-service`, `payment-service`) were externally stopped (`Exited (143)`). All 4 running Spring Boot targets scraped cleanly in **`0.009s`** at `3s` intervals.

## 2. Live Integration Checks

- **MySQL ↔ API Parity:** `incidents=63`, `anomalies=52`, `pending_approvals=0`, `behavioral_invariants=11`, `services=9` (live: `6` UP, `3` DOWN).
- **Grafana:** `GET http://127.0.0.1:3000/api/health` → `200 ok` (`v11.2.2`, UID `cinebook-app-obs`, `var-service` + `from/to` deep-linked).
- **Loki:** `200 OK`, `loki_status: UP` (`0` ERROR streams in 60m window; `30s` cache).
- **Tempo Distributed Trace:** Safe `GET http://localhost:8080/api/catalog/movies` (`200`) produced fresh multi-service trace `7aa3a8c23859e68eb267e807a3633bda` (`99 ms`, `api-gateway` → `catalog-service`, incl. `SELECT cinebook_catalog.movie`).
- **Browser Screenshots:** Not captured — Chrome remote debugging was unavailable (`C:\Users\shivaji\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` missing).
