# AURA-Ops — Testing & Verification Log (`TESTING.md`)

> **Last Updated:** 2026-12-27  
> **Latest Runs (reported separately — never combined):**  
> - **Phase 13 Core Recovery 10-scenario E2E (`task-2201`, isolated SQLite):** `tests/integration/test_core_recovery_workflow_e2e.py -v` → **`9 passed, 0 failed, 1 upstream warning` (`161.09s` / `0:02:41`, exit `0`)**; covers transient timeout/recheck, missing-evidence block + eligible LOW-risk `SIMULATION_ONLY` auto-run, major gateway immediate alert, approve/reject/expiry/SoD/request-investigation, failed verification escalation, HTTP 200 behavioral violation, delivery failure + bounded retry + unack critical escalation, dashboard-closed cycles, and kill-switch RBAC.  
> - **Full 153-test Python suite (`task-2188`, prior to `test_scenario_02` fixture update):** `tests experiments/tests research/tests -v` → **`152 passed, 1 failed, 1 upstream warning` (`423.42s` / `0:07:03`)**; sole fail was `test_scenario_02` fixture hitting honest offline-evidence `MEDIUM` risk floor (updated & passed in `task-2201`). **`SECURITY_HYGIENE_OK` (`462` tracked files, `0` secret matches)**; `pip check`: **`No broken requirements found.`**  
> - **Frontend (`task-2153`, after `NotificationBell.jsx`):** **`19 passed (19)` Vitest (`49.56s`)** + **`vite build` `2,897` modules (`917.87 kB`, `19.93s`)**, `VITEST_EXIT=0 BUILD_EXIT=0`.  
> - **Alembic `0009` DDL check:** `upgrade()`/`downgrade()` verified on isolated in-memory SQLite (`ALEMBIC_0009_DDL_OK`; NOT applied to live MySQL `aura_ops`).  
> - **Live post-test check (`task-2187`):** `incidents=92`, `anomalies=75` (`0` leaks), `audit_events=1169` (`recent_verified_count=189`, `0` new forks), `avg_cycle_ms=20.09 ms`, `OPENAPI_OPS=113`, `OVERVIEW=HEALTHY`, `NOTIF_SUMMARY=MIGRATION_PENDING`.  
> - **Prior `[0.12.32]` full regression (`task-2068`):** **`144/144 passed, 1 warning` (`318.29s`)**.  
> **Scope:** Recorded **actual** executed tests only — zero mocked live telemetry or fabricated results.  
> **Historical Phase 0–3 Automated Suite:** `.\backend\.venv\Scripts\pytest.exe tests -v` → **`10 passed, 0 failed`** (`22.80s`).

---

## 1. Phase 2 — `MyCineBook` Runtime Verification

| Test ID | Objective | Procedure | Expected | Actual | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **P2-01** | MySQL `8.0` startup & healthcheck | `up -d --wait mysql-db` via override (`3307:3306`) | `healthy` | `Up (healthy)` | **PASS** | `docker ps` |
| **P2-02** | Build Java-21 bytecode fat JARs | `mvn -o package -Dmaven.test.skip=true -Dmaven.compiler.release=21` | 7 JARs created | 7 JARs in `.build/jars/` (22.6–70.2 MB) | **PASS** | Maven build logs |
| **P2-03** | Containerized startup of all 9 services | `up -d` with `docker-compose.cinebook.override.yml` | 9/9 `Up`, 7 Spring Boot `Started` | 9/9 `Up`, all 7 logged `Started *Application` | **PASS** | `docker ps`, `docker logs` |
| **P2-04** | Frontend HTTP availability | `GET http://localhost:80/` | HTTP `200` | HTTP `200` (`CineBook` HTML) | **PASS** | `test_cinebook_frontend_and_catalog_workflows` |
| **P2-05** | Gateway → `catalog-service` theaters | `GET http://localhost:8080/api/catalog/theaters` | HTTP `200` | HTTP `200` | **PASS** | `pytest` + live check |
| **P2-06** | Gateway → `catalog-service` featured movies | `GET http://localhost:8080/api/catalog/movies/featured` | HTTP `200` | HTTP `200` | **PASS** | `pytest` + live check |
| **P2-07** | Gateway → `booking-service` booked seats | `GET http://localhost:8080/api/bookings/booked-seats?showtimeId=1` | HTTP `200` | HTTP `200` | **PASS** | `task-464` |
| **P2-08** | `INV-6`: Gateway blocks `/internal/` | `GET http://localhost:8080/api/bookings/internal/active-count` | HTTP `404` | HTTP `404` | **PASS** | `task-464` |
| **P2-09** | `notification-service` internal isolation | Verify host port `8085` closed; `curl http://notification-service:8085/...` from `mycinebook_default` | Host unreachable; internal HTTP `401` | Host closed (`False`); internal HTTP `401` (`Missing or invalid X-Internal-Api-Key`) | **PASS** | `test_internal_endpoints_not_exposed_to_host` |
| **P2-10** | `CorsConfig.java` startup check | Boot 5 resource services with commented `CorsConfig` | Services boot cleanly | All 5 booted cleanly | **PASS** | `docker logs` |
| **P2-11** | Auth (`devOtp`), RBAC & Admin Dashboard E2E | Register local test user -> verify devOtp -> login -> `bookings/my`; test `403` RBAC; admin login -> `admin/dashboard` | Customer & Admin flows pass; RBAC `403` enforced | Register `200 (has_devOtp=True)`, verify `200 (role=CUSTOMER)`, bookings `200`, unauth/cust->admin `403`, admin dashboard `200 (customerCount=1)` after cold warm-up | **PASS** | `pytest` + P2-11 script |
| **P2-12** | Stop/Restart reproducibility & DB volume persistence | `compose stop` then `up -d` (preserve `mycinebook_db_data`), login pre-restart customer, re-run smoke checks | Containers recover & test account persists | Pre-restart test user logged in (`200`, `role=CUSTOMER`); all smoke checks `200`/`404` | **PASS** | `task-464` / `task-473` |
| **P2-13** | Isolated Python `.venv` (`3.14.3`) | Create `backend/.venv`, install core packages, run `pytest` | Clean installs & baseline `tests/test_health.py` pass | Installed FastAPI `0.168.4`, Pydantic `2.14.4`, SQLAlchemy `2.1.10`, etc.; `2 passed` | **PASS** | `task-474` |

---

## 2. Phase 3 — Observability & E2E Telemetry Verification

| Test ID | Objective | Procedure | Expected | Actual | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **P3-01** | Internal Actuator health & endpoint restriction | Query `:9091/actuator/health` & `:9091/actuator/prometheus` via `docker exec`; probe `:9091/actuator/env` & host `:8080/actuator/prometheus` | 7/7 `UP`, `jvm_memory_used_bytes` present; `/actuator/env` `404`; host `:9091` blocked | 7/7 `{"status":"UP"}`; `:9091/actuator/prometheus` `200`; `/actuator/env` `404`; host `8085/9091/4317/4318` blocked | **PASS** | `test_internal_actuator_health_and_prometheus_endpoints`, `test_internal_endpoints_not_exposed_to_host` |
| **P3-02** | Prometheus config validation & targets | Run `promtool check config` and query `http://127.0.0.1:9090/api/v1/targets` | Valid config; `8/8` `up` | `promtool` `SUCCESS`; `8/8` active targets `up` | **PASS** | `test_prometheus_targets_up_and_metric_counter_increments` |
| **P3-03** | Prometheus live counter delta | Record `http_server_requests_seconds_count{service="catalog-service"}`, send 3 `/api/catalog/theaters` GETs, re-query | Counter increments after scrape | `after_val > before_val` confirmed | **PASS** | `test_prometheus_targets_up_and_metric_counter_increments` |
| **P3-04** | Grafana provisioning & 8/8 dashboard panels | Query `/api/health`, `/api/datasources`, and `POST /api/ds/query` across all 8 panels in `cinebook-observability.json` | `database=ok`, 3 datasources, 8/8 panels `200` w/ non-empty frames | All 3 datasources (`aura-prometheus`, `aura-loki`, `aura-tempo`) + 8/8 panels `HTTP 200`, `error=None`, `>=1` frames | **PASS** | `test_grafana_datasources_and_dashboard_panels` |
| **P3-05** | Loki ingestion & PII/secret redaction | Check `/ready`, service labels, Grafana->Loki query, and search Loki for raw passwords/JWTs | 7 Spring services ingested; zero leaked passwords or `eyJ` JWTs | All 7 Spring services present; raw admin password & `eyJ` match counts `0`; `otel_audit2_` & `TestSecretPassword99` leak counts `0` | **PASS** | `test_loki_log_ingestion_and_sensitive_data_redaction`, `task-655` |
| **P3-06** | Multi-service OpenTelemetry trace in Tempo & Grafana | Trigger `/api/admin/dashboard`, query Tempo `/api/search` + `/api/traces/{tid}` and Grafana `aura-tempo` (`queryType=traceId`) | Connected parent/child spans across >= 3 services | Verified 46-span distributed trace across `api-gateway`, `admin-service`, `auth-service`, `catalog-service`, `booking-service`; Grafana->Tempo `HTTP 200` (`1` frame) | **PASS** | `test_tempo_distributed_trace_and_log_correlation`, trace `912fc05db6f07132249ab6e517b8eb3e` |
| **P3-07** | Trace-to-Log MDC correlation | Query Loki for `trace_id=` structured metadata emitted by Spring Boot containers | Correlated `trace_id` / `span_id` on app logs | All 7 Spring Boot services emit `[trace_id=... span_id=...]` extracted into Loki `structured_metadata` | **PASS** | `test_tempo_distributed_trace_and_log_correlation`, `task-655` |
| **P3-08** | Staged resource overhead profiling | Measure `docker stats --no-stream` across Stages 1–5 | Fits within `7.602 GiB` WSL2 cap | Stage 1: `~2,007.2 MiB` → Stage 5: **`~3,010.6 MiB`** (`38.7%` of WSL2 cap) | **PASS** | `docs/DEPLOYMENT.md` §4.2 |
| **P3-09** | Mermaid diagram syntax validation | Parse all 11 diagrams in headless Chrome using Mermaid v11 | Zero syntax errors | `11/11` returned `ok: true` | **PASS** | Mermaid headless check |

---

## 3. Phase 4 — FastAPI Backend Foundation Verification

| Test ID | Objective | Procedure | Expected | Actual | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **P4-00** | Health liveness & `/api/v1/services` smoke | `tests/test_health.py` | HTTP `200`, CineBook services present | `2 passed` | **PASS** | `pytest` (`task-843`) |
| **P4-01** | Unit tests (config, JWT, redaction, normalizer, mocked Prom/Loki/Tempo, RBAC, lifecycle, dedup, audit chain tamper) | `tests/unit/test_phase4_unit.py` | All 8 pass offline | `8 passed` | **PASS** | `task-843` |
| **P4-02** | Live MySQL `aura_ops` connectivity & least-privilege isolation | `tests/integration/test_phase4_integration.py::test_live_health_and_least_privilege_mysql` | `/health` `ok`; `SELECT cinebook_auth` & `DELETE audit_events` denied | Passed (`ProgrammingError`/`OperationalError` raised on denied SQL) | **PASS** | `task-843` |
| **P4-03** | Live E2E: CineBook → Prom/Loki/Tempo → Normalize → Evidence → `MANUAL_TEST` Incident → MySQL → Audit Chain | `tests/integration/test_phase4_integration.py::test_live_full_telemetry_to_incident_persistence_workflow` | 9 services synced (`frontend`/`mysql-db` `UNKNOWN`), real metrics/logs/traces retrieved, 2 evidence linked, chain intact | Passed (`total=9`, `VALID` metric, live Loki & Tempo spans, `intact=True`) | **PASS** | `task-843` |
| **P4-04** | Live Uvicorn Swagger UI & restart persistence | Start `uvicorn 127.0.0.1:8000` -> verify `/health`, `/docs`, `/openapi.json`, persisted ID -> stop -> restart -> re-read | Same `incident_id`, `intact=True`, zero stray port 8000 listener | `19` OpenAPI paths, `/docs` `200`, `same_id: True`, `intact: True` (`checked_count: 3`) | **PASS** | `task-851` |
| **P4-05** | Phase 3 observability regression suite | `tests/observability/test_observability_e2e.py` | `8/8` pass | Deterministic timestamp filter added; `8/8` passed inside full 29-test suite | **PASS** | `task-943` / `task-968` |

---

## 4. Phase 5 — Anomaly Detection Engine Verification

| Test ID | Objective | Procedure | Expected | Actual | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **P5-01** | Data quality, thresholds, Z-score, `std=0`, baselines, Isolation Forest, severity, disagreements, dedup, scheduler, RBAC | `tests/unit/test_phase5_detection_unit.py` | All 8 pass | 8/8 passed (after switching IF test fixture from discrete 15-point grid to continuous Gaussian `n=60`) | **PASS** | `task-950` / `task-968` |
| **P5-02** | Live baselines, IF training & sweep across all 9 services | `tests/integration/test_phase5_integration.py` | 9 services evaluated, missing exporters reported safely, MySQL persistence | Passed (`evaluated=9`, `frontend`/`mysql-db` `MODEL_NOT_READY`) | **PASS** | `task-943` / `task-968` |
| **P5-03** | Live full `TRAIN_ALL` + `RUN_ALL` benchmark | `task-948` | 7/7 Spring Boot models `READY`; cooldown dedup prevents dupes | `TRAIN_ALL` `40.4s` (7 `READY`, 2 `MODEL_NOT_READY`); `RUN_ALL` `51.8s` (`106` checks, `1` flagged, `0` dupes persisted, `disagreements` preserved) | **PASS** | `task-948` |
| **P5-04** | Real Python interpreter RSS/CPU | `Get-Process` on child `python.exe` PID `13032` | Actual RSS (not `.venv` shim) | **`171.2 MB` WS / `171.2 MB` Peak WS**, **`6.78 s` CPU** | **PASS** | `task-967` |
| **P5-05** | Alembic `0002_phase5_anomalies` & least-privilege grants | `alembic upgrade head` + `SHOW GRANTS` | `anomalies` created; zero `cinebook_*` access | `ALEMBIC_RC: 0`; 6 tables in `aura_ops` | **PASS** | `task-929` |

---

## 5. Phase 6 — Evidence-Supported Root-Cause Analysis Verification

| Test ID | Objective | Procedure | Expected | Actual | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **P6-01** | Graph direction, cycles, temporal no-leakage, parallel traces, ranking, ties, `INSUFFICIENT_EVIDENCE`, eval utility, versioned API & RBAC | `tests/unit/test_phase6_rca_unit.py` | 6/6 pass | `6 passed` | **PASS** | `task-1109` |
| **P6-02** | Live RCA against real `AUTO_DETECTED` incident, Prom/Loki/Tempo, MySQL persistence & audit chain | `tests/integration/test_phase6_integration.py` | `CORRELATED`, `probability=None`, `EXPERIMENTALLY_VALIDATED_CAUSE=[]`, chain intact | Passed (`intact=True`) | **PASS** | `task-1109` |
| **P6-03** | Full single-run Phase 3–6 regression suite | `.\backend\.venv\Scripts\python.exe -m pytest tests -v` | `36/36` pass | **`36 passed, 0 failed`** (`145.58s`) | **PASS** | `task-1109` |
| **P6-04** | Alembic `0003_phase6_rca` & least-privilege grants | `alembic upgrade head` | 8 tables in `aura_ops` | `ALEMBIC_RC: 0` (`rca_analyses`, `root_cause_candidates`) | **PASS** | migration run |
