# AURA-Ops — Phase 12C Verification Report (`PHASE_12C_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-26 (updated post-schema validation & Phase 12D prep) | **Phase:** Phase 12C — Behavioral Integration & Observability Completion  
> **Status:** **COMPLETE FOR AUTHORIZED SCOPE** — **`12C-06` (`CREATE VIEW`/`CREATE USER`/`GRANT` on `cinebook_*`), `12C-01` (password rotation + loopback container recreation), optional exporter containers, and Phase 12D await explicit developer approval.**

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

1. **Full single-execution Python regression (`task-2174`, `2026-12-26`):**
   - Command: `.\backend\.venv\Scripts\python.exe -m pytest tests experiments/tests research/tests -v`
   - Result: **`77 passed, 1 failed, 0 skipped` in `293.94s (0:04:53)` (exit code `1`)**
   - **All `7/7` Phase 12C tests, ALL Phase 5–9, 12B, experiments, research, Tempo E2E, AND the fixed Loki `6h` window test (`test_loki_log_ingestion_and_sensitive_data_redaction`) PASSED inside the combined suite.**
   - **Sole failure:** `tests/integration/test_phase4_integration.py::test_live_health_and_least_privilege_mysql` — `GET /health` returned `loki: "unavailable"` because **`GET http://127.0.0.1:3100/ready` transiently returned `HTTP 503 Service Unavailable`** at `2026-12-26T06:06:26.973768Z`. (`tempo /ready` also returned `503` at `06:06:27.957092Z`, recovering via `TempoAdapter`'s `/api/search?limit=1` fallback.) Post-suite verification returned `LOKI_READY=200 ready`, `TEMPO_READY=200 ready`, `LOKI_LABELS=200`. `LokiAdapter.health_check()` remains strictly bound to `/ready` so genuine readiness failures are never masked.
   - *(Prior Phase 12C baseline `task-2079` was `77/78` in `198.67s` + `task-2088` `1/1` Loki `6h` rerun in `2.95s`; both runs are reported separately and never conflated.)*
2. **Compose validation (`task-2021`):**
   - `docker-compose.loopback.override.yml`: **`LOOPBACK_COMPOSE_RC=0`**
   - `observability/compose.observability.yml --profile exporters`: **`EXPORTERS_COMPOSE_RC=0`**
3. **Frontend Vitest & Vite build (`task-2196`, `2026-12-26`):**
   - `npm test -- --run`: **`4 passed (4)` in `31.42s`** (`VITEST_RC=0`)
   - `npm run build`: **`2,874` modules transformed, built in `18.85s`** (`BUILD_RC=0`, `dist/assets/index-BsMMwY8x.js` `624.11 kB`)

---

## 3. Resource Snapshot (`2026-12-26`, `task-2160`)

- **Host RAM:** `TotalRAM_GB=15.69`, **`FreeRAM_GB=0.49`** (`TotalVirt_GB=30.39`, `FreeVirt_GB=4.54`, `DiskC_Free_GB=67.24`, `DiskC_Used_GB=236.22`).
- **Docker Desktop:** `12 CPUs`, ceiling **`8,162,791,424` bytes (`7.602 GiB`)**; **`15/15` containers `Up`** (`cinebook-mysql` `healthy`).
- **Total running container RSS:** **`3,504.45 MiB` (~`3.42 GiB`)** — `cinebook-mysql` `436.3 MiB`, `catalog` `408.6 MiB`, `booking` `398.8 MiB`, `payment` `390.1 MiB`, `admin` `388.5 MiB`, `auth` `383.5 MiB`, `aura-tempo` `295.4 MiB`, `notification` `269.6 MiB`, `api-gateway` `269 MiB`, `aura-alloy` `63.79 MiB`, `aura-loki` `57.36 MiB`, `aura-grafana` `53.98 MiB`, `aura-prometheus` `40.32 MiB`, `aura-otel-collector` `37.73 MiB`, `cinebook-frontend` `11.47 MiB`.
- **Prometheus & Services:** `8/8` targets `up`; `aura_ops.services` (`9`): `7` Spring Boot `UP`, `frontend` & `mysql-db` `UNKNOWN`.
- **Exporters Decision:** `mysqld-exporter` (`64m` cap) and `nginx-exporter` (`32m` cap) intentionally remain **stopped** (`FreeRAM_GB=0.49` + dedicated exporter MySQL user not yet approved).

---

## 4. `12C-01` Security Hardening Change Summary & Rollback (NOT Applied)

### 4.1 Host Port Bindings (`docker-compose.loopback.override.yml`)

| Container | Current Live Binding | Proposed Hardened Binding |
| :--- | :--- | :--- |
| `cinebook-mysql` | `0.0.0.0:3307->3306/tcp, [::]:3307->3306/tcp` | `127.0.0.1:3307:3306` |
| `cinebook-frontend` | `0.0.0.0:80->80/tcp, [::]:80->80/tcp` | `127.0.0.1:80:80` |
| `cinebook-api-gateway` | `0.0.0.0:8080->8080/tcp, [::]:8080->8080/tcp` | `127.0.0.1:8080:8080` |
| `cinebook-auth-service` | `0.0.0.0:8081->8081/tcp, [::]:8081->8081/tcp` | `127.0.0.1:8081:8081` |
| `cinebook-catalog-service` | `0.0.0.0:8082->8082/tcp, [::]:8082->8082/tcp` | `127.0.0.1:8082:8082` |
| `cinebook-booking-service` | `0.0.0.0:8083->8083/tcp, [::]:8083->8083/tcp` | `127.0.0.1:8083:8083` |
| `cinebook-payment-service` | `0.0.0.0:8084->8084/tcp, [::]:8084->8084/tcp` | `127.0.0.1:8084:8084` |
| `cinebook-admin-service` | `0.0.0.0:8086->8086/tcp, [::]:8086->8086/tcp` | `127.0.0.1:8086:8086` |

*Already internal/loopback:* `cinebook-notification-service` (`8085/tcp`), `aura-otel-collector` (`4317-4318/tcp`), `prometheus` (`127.0.0.1:9090`), `grafana` (`127.0.0.1:3000`), `loki` (`127.0.0.1:3100`), `tempo` (`127.0.0.1:3200`), `alloy` (`127.0.0.1:12345`).

- **Apply (after approval, preserves `mycinebook_db_data` — never `-v`):**
  `docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml -f docker-compose.loopback.override.yml up -d`
- **Rollback:**
  `docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d`

### 4.2 `aura_ops_app` MySQL Password Rotation Procedure (NOT Executed; Zero Secrets Printed)

1. Generate a CSPRNG secret (`≥16` chars, recommended `32` alphanumeric chars via `secrets.token_urlsafe(24)` with no URL-reserved symbols) locally into a temporary variable without echoing to stdout/chat/Git.
2. Back up `backend/.env` locally outside Git (`backend/.env.bak`).
3. Rotate via authorized MySQL root session inside `cinebook-mysql`:
   `ALTER USER 'aura_ops_app'@'%' IDENTIFIED BY '<NEW_CSPRNG_SECRET>'; FLUSH PRIVILEGES;` (and check `@'127.0.0.1'` / `@'localhost'` entries if present).
4. Atomically update `DATABASE_URL` in `backend/.env`, restart FastAPI, and verify `GET /health` returns `mysql: "ok"` + `SELECT 1 FROM cinebook_auth.customer` still denied.
5. Delete `backend/.env.bak` only after verification. **Rollback:** restore `DATABASE_URL` from `backend/.env.bak` and re-apply previous password via root `ALTER USER`.

---

## 5. `12C-06` Schema Validation Summary (NOT Executed)

- Full `information_schema.COLUMNS` validation passed with **`TOTAL_MISSING_REFS = 0`**; confirmed `aura_ops_ro` count = `0`, `aura_ops_ro_views` count = `0`.
- Fixed 4 real bugs in [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql): added `v_inv01_orphan_seat_locks`, cast `bit(1)` `is_active` columns, preserved raw `varchar(20)` `movie.duration`, and replaced `CROSS JOIN commission_config` with scalar subquery + `gross_booking_sales`.
- Confirmed `cinebook_booking.booking` lacks `cancelled_at` (`INV-05` requires external `booking-service` cancellation logs; otherwise `INSUFFICIENT_EVIDENCE`). Full 11-invariant mapping & rollback SQL in [READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md).

---

## 6. Remaining Blockers / Approval Gates Before Phase 12D

- **`12C-06` (`P8-04`, BLOCKED):** Explicit developer approval required before executing `CREATE DATABASE` / `CREATE VIEW` / `CREATE USER 'aura_ops_ro'` / `GRANT SELECT` in [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql).
- **`12C-01` (`OPS-02`, PARTIAL):** Explicit approval required to rotate `aura_ops_app` password (≥16 chars) and apply `docker-compose.loopback.override.yml`.
- **Optional Exporters (`P3-05`/`P3-06`):** Deferred while `FreeRAM_GB=0.49` and dedicated exporter account unapproved.
- **Next Phase:** **Phase 12D** — plan & safety policy ready at [PHASE_12D_IMPLEMENTATION_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PHASE_12D_IMPLEMENTATION_PLAN.md) & [EXPERIMENT_SAFETY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_SAFETY.md) (residual leakage at `experiment_runner.py` lines `141` & `252` documented for 12D refactor). **Awaiting approval.**
