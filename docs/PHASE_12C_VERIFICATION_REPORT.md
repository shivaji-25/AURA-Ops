# AURA-Ops — Phase 12C Verification Report (`PHASE_12C_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-25 | **Phase:** Phase 12C — Behavioral Integration & Observability Completion  
> **Status:** **COMPLETE FOR AUTHORIZED SCOPE** — **`12C-06` (`CREATE VIEW`/`CREATE USER`/`GRANT` on `cinebook_*`) and `12C-01` (password rotation + loopback container recreation) await explicit developer approval.**

---

## 1. Completed Tasks

| Task ID | Outcome | Evidence |
| :--- | :---: | :--- |
| `12C-01` | **Security review + optional loopback overlay** | Inspected all Docker host port bindings (`cinebook-mysql:3307`, `frontend:80`, `api-gateway:8080`, microservices `8081–8084,8086` bound `0.0.0.0`/`[::]`; observability stack loopback-only). Created [docker-compose.loopback.override.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docker-compose.loopback.override.yml), validated with `docker compose config --quiet` (`LOOPBACK_COMPOSE_RC=0`). Did NOT recreate containers or rotate password without approval. |
| `12C-02` | **RCA behavioral invariant integration** | Wired `map_evaluation_rows_to_rca_evidence()` into [incident_analyzer.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/incident_analyzer.py), [candidate_generator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/candidate_generator.py), [evidence_evaluator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/evidence_evaluator.py), [ranking_engine.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/ranking_engine.py), [rca_engine.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/rca_engine.py), and [rca_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/rca_service.py). Fixed two real bugs uncovered by live integration tests: (1) unlinked `INSUFFICIENT_EVIDENCE` sweeps masking linked `FAILED` rows, and (2) loop-variable reuse in `RankingEngine.rank()` when serializing evidence lists. Preserved `ranker-v1.0` baseline comparison inside `explanation_json.baseline_comparison_ranker_v1`. |
| `12C-03` | **Active diagnostics behavioral probe wiring** | Added `ProbeRegistry.with_behavioral_probes()` (`9` probes: `6` operational + `3` behavioral; `ProbeRegistry()` stays `6` for backward compatibility). Enforced read-only, positive cost, timeout, role rank, `BEHAVIORAL_API` source check, and per-minute rate limiting in [eligibility.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/diagnostics/eligibility.py) and [probe_executor.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/diagnostics/probe_executor.py). All 3 behavioral probes honestly report `LIKELIHOOD_UNAVAILABLE` (`IG=None`, `utility=None`). |
| `12C-04` | **Modular `InvariantScheduler`** | Created [invariant_scheduler.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/invariant_scheduler.py) with overlap lock, MySQL `GET_LOCK`/`RELEASE_LOCK` cross-process safety, bounded `asyncio.wait_for` timeout, bounded error backoff + auto-pause (`max_consecutive_errors=5`), `deque(maxlen=25)` history, and `INVARIANT_SCHEDULER_CYCLE` audit records. Disabled by default (`INVARIANT_SCHEDULER_ENABLED=false`) to stay laptop-friendly. Exposed `GET /api/v1/invariants/scheduler/status` (`VIEWER+`). |
| `12C-05` | **Behavioral correlation workflow verified** | Verified `evaluation → evidence → behavioral anomaly → deduplicated incident → RCA (ranker-v1.1 + v1.0 baseline) → diagnostics (LIKELIHOOD_UNAVAILABLE + hints) → SIMULATION_ONLY recommendation`. Verified `INSUFFICIENT_EVIDENCE` never creates false failure incidents. |
| `12C-06` | **RO DB views proposal (BLOCKED pending approval)** | Read-only `information_schema.COLUMNS` inspection corrected `settlement` table name and caught that `cinebook_booking.booking` lacks `cancelled_at` (`INV-05`). Drafted [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql) (ZERO DDL/DCL executed; zero PII/secrets). |
| `12C-07` | **Optional exporter profiles & honest dashboard health** | Added internal-only `profiles: ["exporters"]` (`mysqld-exporter` `64m` cap + `nginx-exporter` `32m` cap) to [compose.observability.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/compose.observability.yml) (`EXPORTERS_COMPOSE_RC=0`) + [nginx-status.conf](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/exporters/nginx-status.conf). Updated [MonitoringPages.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/MonitoringPages.jsx) & [Badge.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/components/Badge.jsx) so `UNKNOWN` services are never framed as healthy. |
| `12C-08` | **Tests & docs** | Added 5 Phase 12C unit tests, 2 live integration tests, and 1 Vitest assertion for `UNKNOWN` health rendering. Created `MASTER_COMPLETION_TRACKER.md`, `BEHAVIORAL_INTEGRATION.md`, `INVARIANT_SCHEDULER.md`, updated `TELEMETRY_INVENTORY.md` & `READ_ONLY_EVIDENCE_ACCESS_PLAN.md`. |

---

## 2. Actual Test & Build Results (Reported Honestly)

1. **Full single-execution Python regression (`task-2079`):**
   - Command: `.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v`
   - Result: **`77 passed, 1 failed, 0 skipped` in `198.67s` (exit code `1`)**
   - All **7/7** Phase 12C tests (5 unit + 2 live integration) **PASSED**.
   - Single failure: `test_loki_log_ingestion_and_sensitive_data_redaction` — Loki's `/loki/api/v1/label/service/values` defaults to a `1h` window; containers had been running >3 hours, so startup logs were older than `1h` (`default_1h -> ['frontend']`, while `last_6h -> all 9 services`).
2. **Fix & targeted Loki verification (`task-2088`):**
   - Updated [test_observability_e2e.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/tests/observability/test_observability_e2e.py) to pass an explicit `6h` `start`/`end` window for label discovery, secret-redaction check (stricter), and Grafana Loki datasource query.
   - Result: **`1 passed, 7 deselected in 2.95s` (exit code `0`)**.
   - *(Note: `77/78` + `1/1` targeted rerun is reported separately — a single combined `78/78` rerun can be executed in Phase 12F or on demand.)*
3. **Compose validation (`task-2021`):**
   - `docker-compose.loopback.override.yml`: **`LOOPBACK_COMPOSE_RC=0`**
   - `observability/compose.observability.yml --profile exporters`: **`EXPORTERS_COMPOSE_RC=0`**
4. **Frontend Vitest & Vite build (`task-2022`):**
   - `npm test -- --run`: **`4 passed (4)` in `21.53s`** (exit code `0`)
   - `npm run build`: **`2,874` modules transformed, built in `3m 41s`** (exit code `0`)

---

## 3. Resource Snapshot (`task-2088`)

- **Host RAM:** `TotalRAM_GB=15.69`, **`FreeRAM_GB=0.62`** (Docker Desktop allocated `7.602 GiB`)
- **Container memory highlights:** `cinebook-mysql` `462.6 MiB`, `cinebook-catalog-service` `434.3 MiB`, `cinebook-booking-service` `410.3 MiB`, `cinebook-admin-service` `402.5 MiB`, `cinebook-auth-service` `401.9 MiB` (momentary CPU spike `529.85%` during snapshot), `cinebook-payment-service` `391.2 MiB`, `cinebook-api-gateway` `351.8 MiB`, `cinebook-notification-service` `261 MiB`, `aura-tempo` `125.8 MiB`, `aura-loki` `98.15 MiB`, `aura-alloy` `62.95 MiB`, `aura-grafana` `54.89 MiB`, `aura-prometheus` `50.12 MiB`, `aura-otel-collector` `38.21 MiB`, `cinebook-frontend` `11.81 MiB`.
- **Total running container RSS:** ~`3.56 GiB` (optional exporter profile intentionally kept stopped to protect limited host RAM).

---

## 4. Remaining Blockers / Approval Gates Before Phase 12D

- **`12C-06` (`P8-04`, BLOCKED):** Explicit developer approval required before running `CREATE DATABASE` / `CREATE VIEW` / `CREATE USER 'aura_ops_ro'` in [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql).
- **`12C-01` (`OPS-02`, PARTIAL):** Explicit approval required to rotate the `aura_ops_app` MySQL password to 16+ chars and apply `docker-compose.loopback.override.yml`.
- **Next Phase:** **Phase 12D** (genuine non-leaking `RcaEngine` experiments & isolated fault runs) — awaiting approval.
