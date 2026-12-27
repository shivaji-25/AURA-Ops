# AURA-Ops — Swagger / OpenAPI Live Audit & 15-Module Status (`SWAGGER_API_AUDIT.md`)

> **Date:** 2026-12-26  
> **Backend URL:** `http://127.0.0.1:8000` (Swagger UI: `/docs`, ReDoc: `/redoc`, OpenAPI: `/openapi.json`)  
> **Frontend URL:** `http://localhost:5173` (live HTTP `200`; Vite build `2,896` modules / `911.72 kB`, `19/19` Vitest in `task-1250`)  
> **MySQL Database:** `aura_ops` (`alembic_version = 0007_phase12b_auth_users`, `18` tables)  
> **Safety Mode:** Strictly `SIMULATION_ONLY` remediation; zero destructive live `POST`/`PATCH` mutations executed during sweep.

---

## 1. 15-Module End-to-End Verification Matrix

| API Module | Frontend | Backend | Database | Swagger | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Health | Verified (`useLiveHealth` / top bar; `:5173 -> 200`) | Verified (`2/2` GET: `/health`, `/health/live` -> `200`; `mysql/prometheus/loki/tempo: ok`) | Verified (live `ping_database()` OK) | Typed (`2/2` JSON schemas) | **VERIFIED_LIVE** |
| Authentication | Verified (`LoginPage.jsx`; `19/19` Vitest) | Verified (`/auth/me`: `401` unauth / `200` viewer; `/auth/login {} -> 422`; `POST /logout` not mutated live) | Verified (`aura_ops_users=2`, `revoked_tokens=3`) | Typed (`3/3` JSON schemas; `HTTPBearer`) | **VERIFIED_LIVE (READ) / SCHEMA_ONLY (WRITE)** |
| System Overview | Verified (`MonitoringPages.jsx` + `useOverviewData.js`) | Verified (`2/2` GET: `/overview/summary`, `/overview/activity` -> `200`; `limit=1/8/25 -> 200`, `0/26/abc -> 422`, unauth `-> 401`) | Verified (live aggregates over `services=9`, `incidents=81`, `anomalies=59`) | Typed (`2/2` JSON schemas; `OverviewActivityResponse`) | **VERIFIED_LIVE** |
| Service Health | Verified (`ServiceHealthPage.jsx`) | Verified (`8/8` `services` GET + `6/6` `telemetry` GET -> `200`; `POST /services/sync` & `PATCH` not mutated live) | Verified (`services=9`) | Typed (`10/10` `services`; `5/6` `telemetry` + `1` dynamic `metric-templates`) | **VERIFIED_LIVE (READ)** |
| Incidents | Verified (`IncidentMonitoringPage.jsx`) | Verified (`8/8` GET -> `200`, incl. CSV export `text/csv`; invalid ID `-> 422`, missing `-> 404`; `4` write routes not mutated live) | Verified (`incidents=81`) | Typed (`11/11` JSON + `1` `text/plain` CSV) | **VERIFIED_LIVE (READ)** |
| Anomalies | Verified (`AnomalyTimelinePage.jsx` + `useAnomaliesData.js`) | Verified (`8/8` `anomalies` + `3/3` `detection` GET -> `200`, incl. CSV export; `POST /detection/run` viewer `-> 403`) | Verified (`anomalies=59`) | Typed (`7/7` `anomalies` + `1` CSV; `5/5` `detection`) | **VERIFIED_LIVE (READ)** |
| RCA | Verified (`RcaDashboardPage.jsx` + `useRcaData.js`) | Verified (`10/10` GET -> `200`, incl. JSON/CSV export & `/compare`; `POST /analyze` not mutated live) | Verified (`rca_analyses=105`, `root_cause_candidates=4093`) | Typed (`10/10` JSON + `1` CSV) | **VERIFIED_LIVE (READ)** |
| Evidence | Verified (`EvidenceExplorerPage.jsx` + `useEvidenceData.js`) | Verified (`8/8` GET -> `200`, incl. trace correlate & CSV export; `POST /evidence` not mutated live) | Verified (`evidence_references=155`) | Typed (`8/8` JSON + `1` CSV) | **VERIFIED_LIVE (READ)** |
| Diagnostics | Verified (`ActiveDiagnosticsPage.jsx` + `useDiagnosticsData.js`) | Verified (`5/5` GET -> `200`; missing session `-> 404`; `POST /evaluate` & `/run` not mutated live) | Verified (`diagnostic_sessions=20`, `probe_executions=40`) | Typed (`7/7` JSON schemas) | **VERIFIED_LIVE (READ)** |
| Invariants | Verified (`BehavioralValidationPage.jsx` + `useInvariantsData.js`) | Verified (`8/8` GET -> `200`; `POST /evaluate*` not mutated live) | Verified (`behavioral_invariants=11`, `invariant_evaluations=396`) | Typed (`10/10` JSON schemas) | **VERIFIED_LIVE (READ)** |
| Recommendations | Verified (`RecommendationsSimplifiedPage.jsx` + `useRecommendationsData.js`) | Verified (`4/4` GET -> `200`; `POST /recommend`, `/simulate` not mutated live) | Verified (`remediation_actions=18`) | Typed (`12/12` `remediation` tag total) | **VERIFIED_LIVE (READ) / SIMULATION_ONLY** |
| Approvals | Verified (`ApprovalCenterPage.jsx` + `useApprovalsData.js`) | Verified (`1/1` GET `/approvals` -> `200`; `POST /approve`, `/reject` not mutated live) | Verified (`recovery_approvals=17`) | Typed (under `remediation` tag) | **VERIFIED_LIVE (READ) / SIMULATION_ONLY** |
| Recovery Verification | Verified (`RecoveryVerificationPage.jsx` + `useVerificationData.js`) | Verified (`3/3` GET: `/executions/{id}`, `/verification/executions`, `/verification/{id}` -> `200`) | Verified (`recovery_executions=16`, `recovery_verifications=16`) | Typed (under `remediation` tag) | **VERIFIED_LIVE (SIMULATED_DATA)** |
| Audit History | Verified (`AuditHistoryPage.jsx` + `useAuditData.js`) | Verified (`4/4` GET: `/audit`, `/summary`, `/export` -> `200`; `/verify-chain` `VIEWER -> 403 / ADMIN -> 200`) | Verified (`audit_events=937`; **`aura_ops_app` `SELECT, INSERT` only**; pre-existing chain fork `first_broken_id=548`) | Typed (`3/3` JSON + `1` CSV) | **VERIFIED_LIVE (CHAIN_FORK_KNOWN)** |
| User Management | Verified (`UsersPage.jsx`) | Verified (`GET /users` `VIEWER -> 403 / ADMIN -> 200`; `POST /users` `VIEWER -> 403`; writes not mutated live) | Verified (`aura_ops_users=2`) | Typed (`3/3` JSON schemas) | **VERIFIED_LIVE (READ)** |

> **Interactive Browser Check:** Visual inspection of `http://127.0.0.1:8000/docs` via Chrome DevTools is **`BLOCKED`** (`Could not find DevToolsActivePort for chrome at C:\Users\shivaji\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`). All verification above is HTTP/OpenAPI/SQL/pytest/Vitest evidence — no browser screenshots were captured.

---

## 2. OpenAPI & Swagger Fixes Summary

- **Total Operations:** `104` (`82 GET`, `18 POST`, `4 PATCH`), `15` tags.
- **Root Cause Fixed:** `GET /api/v1/overview/activity` (`limit` integer, default `8`, min `1`, max `25`) previously returned untyped `dict[str, Any]` (showing `{"additionalProp1": {}}` in Swagger), and a stale uvicorn process (`PID 18296`) served an older `101`-operation spec.
- **Schema Coverage:** Generic JSON response schemas reduced **`50` → `1`** across `104` operations via [responses.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/responses.py) (`653` lines, `57` Pydantic v2 models). The sole remaining dynamic JSON schema is `GET /api/v1/telemetry/metric-templates` (`dict[str, list[dict[str, str]]]`). All `5` CSV exports declare `response_class=PlainTextResponse` (`text/plain`).
- **5 Pydantic Field-Type Fixes:** `LiveHealthSnapshotResponse.open_availability_incidents`, `SingleServiceHealthResponse.potential_impact`, `ServiceFullDetailsResponse` (`logs`, `traces`, `scrape_availability_history`), `IncidentTelemetryResponse` (`logs`, `traces`), and `AnomalyDetailsResponse` (`evidence`, `logs`, `traces`).

## 3. Slowest Live GET Endpoints Observed (`task-1418`)

1. `/api/v1/services/1/details` — `3009.3 ms`
2. `/api/v1/incidents/80/telemetry` — `2638.7 ms`
3. `/api/v1/telemetry/status` — `1916.2 ms`
4. `/api/v1/evidence/correlate/trace/614ae0d4734d8d055b0bd7fa1fdd6592` — `1835.2 ms`
5. `/api/v1/detection/baselines` — `1821.3 ms`

## 4. Verification Runs (Reported Separately)

- **Live Backend Sweep (`task-1418`):** `77/77` GET -> `200`, `PUBLIC_ROUTES` (`/` `307 -> /docs`, `/favicon.ico` `204`, `/docs` `200`, `/redoc` `200`, `/openapi.json` `200`, `/health/live` `200`, `/health` `200`), `ADMIN_RBAC` (`403`/`200`), `OVERVIEW_ACTIVITY_LIMITS` (`1/8/25 -> 200`, `0/26/abc -> 422`).
- **Supplemental Live Checks:** `/api/v1/auth/me` (`401` unauth, `200` viewer), unknown route `404`, `4/4` list CSV exports `200 text/csv; charset=utf-8`, `/rca/analyses/1/export?format=csv` `401` unauth, `INCIDENT_INVALID_ID -> 422`, `INCIDENT_MISSING -> 404`, `LOGIN_BAD_BODY -> 422`, `USERS_POST_VIEWER -> 403`, `DETECTION_RUN_VIEWER -> 403`, `DIAG_SESSION_MISSING -> 404`.
- **Swagger Schema Pytest (`task-1419`):** `2 passed, 1 warning` (`26.52s`).
- **Pre-Phase-2 Backend Pytest (`task-1337`):** `12 passed, 1 warning` (`39.87s`).
- **Prior Frontend Suite (`task-1250`, no frontend edits since):** `19 passed (19)` Vitest (`43.20s`) + `vite build` (`2,896` modules, `911.72 kB`, `25.02s`).
- **Security Hygiene:** `SECURITY_HYGIENE_OK` (`462` tracked files, `0` secret matches).
- **Prior Full Backend Suite (`task-990`):** `126 passed, 7 failed, 1 warning` (`427.81s`; `6` failures caused by pre-existing `audit_events` fork at `first_broken_id=548`, `1` transient `504` on `http://localhost:8080/api/admin/dashboard`).

## 5. Known Disclosures & Remaining Limitations

- `audit_events` append-only SHA-256 chain fork at `first_broken_id=548` (pre-existing, untouched; `aura_ops_app` holds `SELECT, INSERT` only).
- `22` mutating endpoints (`18 POST`, `4 PATCH`) were not executed destructively against live operational data in this read-only verification sweep.
- Remediation remains strictly `SIMULATION_ONLY`; `16/16` recovery verifications are `SIMULATED_VERIFICATION`.
- `cinebook-frontend` (Nginx) and `cinebook-mysql` lack Prometheus exporters (`N/A` shown honestly).
