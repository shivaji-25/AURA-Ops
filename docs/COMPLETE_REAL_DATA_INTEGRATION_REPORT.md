# AURA-Ops — Complete Real-Data Integration Report (All 13 Dashboard Modules)

> **Date:** 2026-12-26  
> **Repository:** `C:\Users\shivaji\OneDrive\Desktop\AURA-Ops`  
> **Environment:** Windows 11 Home Single Language (`15.69 GB` RAM, `0.90 GB` free, `12` logical CPUs, `79%` host CPU, `56.58 GB` free C:); Docker Desktop `29.10.2` / Compose `v5.8.1` / WSL2 (`8` vCPU, `7.755 GiB` RAM ceiling); **`15/15` containers Up** (`~43.7%` total CPU, `~3.63 GiB` RAM at `3h` uptime).  
> **Safety Mode:** Strictly `SIMULATION_ONLY` remediation (`resolves_real_incident=False`). Zero `MyCineBook/` business edits, zero Docker volume deletions, zero CineBook business mutations, zero `audit_events` edits.

---

## 1. 13-Module Full-Stack Integration Matrix

| Module | Frontend | Backend | REST API | Database | Telemetry | Real Data | Security | Automated Tests | Final Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 01. System Overview | `MonitoringPages.jsx` + `useOverviewData.js` (`5s/15s`) | `overview_service.py` | `GET /overview/{summary,activity}` (`2/2` `200`, typed) | `services=9`, `incidents=84*`, `anomalies=62*` | Prom (`uri!~"/actuator.*"`), Loki | Live SQL + Prom (excludes `/actuator` scrapes) | `require_viewer`, `401` unauth | `test_module01`, `test_overview_module`, Vitest `19/19` | **VERIFIED_LIVE** |
| 02. Service Health | `ServiceHealthPage.jsx` + `useLiveHealth.js` (`3s` base) | `realtime_health_monitor.py`, `service_health_engine.py` | `GET /services/*` (`8/8` `200`) + `telemetry/*` (`6/6` `200`) | `services=9` (all `UP` in live snapshot) | Prom (`8/8` UP), HTTP `:80`, MySQL ping | Live JVM/HTTP; `frontend`/`mysql-db` lack exporters (`N/A` / `UNKNOWN` on Prom-only summary) | `require_viewer`; `PATCH` `ADMIN` | `test_module02`, `test_realtime_health_monitor`, Vitest | **VERIFIED_LIVE** |
| 03. Incident Monitoring | `IncidentMonitoringPage.jsx` + `useIncidentsData.js` (`5s`) | `incident_service.py` | `GET /incidents/*` (`8/8` `200`, incl. CSV) | `incidents=84*` (`36` `AUTO_DETECTED`, `45` `MANUAL_TEST` pre-pytest) | Prom/Loki/Tempo on-demand | Live DB + provenance separation | `require_viewer`; writes `OPERATOR+` | `test_module03`, Vitest | **VERIFIED_LIVE (READ)** |
| 04. Anomaly Timeline | `AnomalyTimelinePage.jsx` + `useAnomaliesData.js` (`5s/15s`) | `detection/*`, `anomaly_service.py` | `GET /anomalies/*` (`8/8`) + `detection/*` (`3/3`) `200` | `anomalies=62*` (pre-pytest: `17` INV, `3` IF, `8` THR, `31` ZS) | Prom (`uri!~"/actuator.*"`), Loki, Tempo | Real metrics/IF models; zero fake baselines | `require_viewer`; `/detection/run` `OPERATOR+` (`VIEWER -> 403`) | `test_module04`, `test_phase5_*`, Vitest | **VERIFIED_LIVE (READ)** |
| 05. Root-Cause Analysis | `RcaDashboardPage.jsx` + `useRcaData.js` (`20s`) | `rca_service.py`, `trace_analyzer.py` | `GET /rca/*` (`10/10` `200`, incl. `/compare`, export) | `rca_analyses=110*`, `root_cause_candidates=4093` (pre-pytest) | Prom, Loki, Tempo (Actuator filtered), NetworkX `9n/18e` | Evidence-backed; heuristic belief provenance preserved | `require_viewer`; `POST /analyze` `OPERATOR+` | `test_module05`, `test_phase6_unit`, `test_phase6_integration` (chain fork) | **VERIFIED_LIVE (READ)** |
| 06. Evidence Explorer | `EvidenceExplorerPage.jsx` + `useEvidenceData.js` (`12s`) | `evidence_service.py`, `evidence_repo.py` | `GET /evidence/*` (`8/8` `200`, incl. trace correlate, CSV) | `evidence_references=162*` (pre-pytest: `70` M, `40` P, `28` T, `17` INV) | Prom, Loki, Tempo (non-Actuator) | Real bounded refs + redaction | `require_viewer`, secret redaction | `test_module06`, Vitest | **VERIFIED_LIVE (READ)** |
| 07. Active Diagnostics | `ActiveDiagnosticsPage.jsx` + `useDiagnosticsData.js` (on-demand) | `diagnostics/*` | `GET /diagnostics/*` (`5/5` `200`) | `diagnostic_sessions=21*`, `probe_executions=42*` | Prom, Loki, Tempo, RO DB | Shannon entropy, IG/Cost, Bayesian updates; no auto-probes | Read-only allowlisted probes, `OPERATOR+` run | `test_phase7_diagnostics_unit`, `test_phase7_integration` (chain fork), Vitest | **VERIFIED_LIVE (READ)** |
| 08. Behavioral Validation | `BehavioralValidationPage.jsx` + `useInvariantsData.js` (`15s`) | `invariants/*` (`evidence_collector.py`, `invariant_engine.py`, `db_evidence_adapter.py`) | `GET /invariants/*` (`8/8` `200`) | `behavioral_invariants=11`, `invariant_evaluations=420*`, `11/11` `aura_ops_ro_views` | Live Gateway API (`INV-06`), `aura_ops_ro_views` (`10` empty, `v_inv09` `total_reviews=0`) | `INV-06 PASSED`; `10/11 INSUFFICIENT_EVIDENCE` (empty CineBook business DB) | `aura_ops_ro` `SELECT`-only on `aura_ops_ro_views.*` | `test_phase8_unit`, `test_phase12c_06/07`, `test_real_data_fixes`, Vitest | **INSUFFICIENT_EVIDENCE (10/11)** |
| 09. Recommendations | `RecommendationsSimplifiedPage.jsx` + `useRecommendationsData.js` (`15s`) | `remediation/recommendation_engine.py` | `GET /remediation/{actions,recommendations,history}/*` (`4/4` `200`) | `remediation_actions=19*` | Reads RCA/evidence/service health | Policy-bound `SIMULATION_ONLY` actions | `require_viewer`; generate `OPERATOR+` | `test_phase9_unit`, Vitest | **SIMULATION_ONLY** |
| 10. Approval Center | `ApprovalCenterPage.jsx` + `useApprovalsData.js` (`10s`) | `remediation/approval_engine.py` | `GET /approvals` (`200`) | `recovery_approvals=18*` | N/A (workflow DB) | Persisted approvals (`17` `APPROVED` pre-pytest); SoD & expiry | `APPROVER`/`ADMIN`, hides `binding_hash`, confirm step | `test_phase9_unit`, Vitest | **SIMULATION_ONLY** |
| 11. Recovery Verification | `RecoveryVerificationPage.jsx` + `useVerificationData.js` (`15s`) | `remediation/verification_engine.py` | `GET /verification/executions`, `/verification/{id}`, `/remediation/executions/{id}` (`3/3` `200`) | `recovery_executions=17*`, `recovery_verifications=17*` | Strictly labeled `SIMULATED_VERIFICATION` | `resolves_real_incident=False`; never claims real MTTR | `SIMULATION_ONLY` guard | `test_phase9_unit`, Vitest | **SIMULATION_ONLY** |
| 12. Audit History | `AuditHistoryPage.jsx` + `useAuditData.js` (`15s`) | `audit_service.py` | `GET /audit`, `/summary`, `/export` (`200`); `/verify-chain` (`403`/`200`) | `audit_events=992*` (`SELECT, INSERT` only for `aura_ops_app`) | N/A | Real events; **pre-existing SHA-256 fork at `first_broken_id=548`** | Append-only DB grant; manual `ADMIN` verify | `test_database_audit_stabilization`, Vitest | **VERIFIED_LIVE (CHAIN_FORK_KNOWN)** |
| 13. User Management | `UsersPage.jsx` + `LoginPage.jsx` | `auth.py`, `users.py`, `security.py`, `passwords.py` | `GET /auth/me` (`401`/`200`), `GET /users` (`403`/`200`) | `aura_ops_users=2`, `revoked_tokens=3` | N/A | Real AURA-Ops DB accounts (`shivaji` `ADMIN`, `viewr` `VIEWER`); CineBook users isolated | Argon2id, HttpOnly cookie, CSRF, rate limit, no hashes exposed | `test_phase12b_auth_security_unit`, Vitest | **VERIFIED_LIVE (READ)** |

\* *Counts marked `*` include records appended by the live integration test suite (`tests/integration/test_phase4..9_*.py`) during `task-1564`. Pre-pytest baseline counts: `incidents=81`, `anomalies=59`, `evidence_references=155`, `rca_analyses=105`, `diagnostic_sessions=20`, `probe_executions=40`, `invariant_evaluations=396`, `remediation_actions=18`, `recovery_approvals=17`, `recovery_executions=16`, `recovery_verifications=16`, `audit_events=937`.*

---

## 2. Confirmed Bugs Found & Fixed in This Integration Pass

1. **98.1% Actuator Scrape Pollution in Prometheus HTTP Metrics ([prometheus.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/adapters/prometheus.py), [cinebook-observability.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/grafana/dashboards/cinebook-observability.json)):**
   - *Before:* `api-gateway` counted `3,054 / 3,112` `/actuator/prometheus` scrape requests as customer traffic (`0.343 req/s`, understated `49.8 ms` P95 latency!).
   - *Fix:* Added `uri!~"/actuator.*"` to all `7` HTTP PromQL templates in `PrometheusAdapter` (`METRIC_TEMPLATES` + `GROUPED_METRIC_TEMPLATES`) and Grafana dashboard panels `5`, `6`, `7`.
   - *After (live):* `api-gateway` total non-Actuator requests dropped `3,112 → 61` (`0.010 req/s` / `612.9 ms` customer P95 when traffic present; honestly `None` when idle in 1m window!).
2. **Tempo Trace Flooding by `/actuator/prometheus` ([tempo.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/adapters/tempo.py)):**
   - *Before:* `TEMPO_LAST_20` returned `0/20` non-Actuator customer traces.
   - *Fix:* Updated `TempoAdapter.search_traces()` to emit TraceQL `name !~ ".*actuator.*"` by default (`exclude_actuator: bool = True`).
   - *After (live):* `/api/v1/telemetry/traces?limit=5` returned **`5/5` real traces with `0` Actuator noise** (`api-gateway -> catalog-service` `24 ms`, `79 ms`, `98 ms`).
3. **Silent `_infra_status()` Attribute Bug in Behavioral Collector ([evidence_collector.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/invariants/evidence_collector.py)):**
   - *Before:* Called non-existent `self.prometheus.query_metric(...)` inside a broad `except`, silently recording `infrastructure_status="UNKNOWN"` on every live invariant evaluation.
   - *Fix:* Switched to `self.prometheus.query_instant(service_name, "service_up")` checking `data_quality_status == "VALID"` and `float(res.metric_value) == 1.0`.
   - *After (live):* Returns `{'api-gateway': 'NORMAL', 'booking-service': 'NORMAL'}`.
4. **Misleading Empty RO View Explanation ([invariant_engine.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/invariants/invariant_engine.py)):**
   - *Before:* Printed `"(e.g., RO DB view not approved)"` even when `aura_ops_ro_views` IS approved and accessible.
   - *Fix:* Distinguishes `#empty` (`no eligible CineBook workflow rows`), `ro_db://aura_ops_ro_views/` (`requires additional correlation data`), `ro_db://unavailable/`, and `blocked://` (`approval required`).
5. **Earlier Swagger/OpenAPI Typed Schemas ([responses.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/responses.py)):** Reduced generic JSON schemas **`50 → 1`** across `104` operations (sole dynamic JSON: `GET /api/v1/telemetry/metric-templates`). See [SWAGGER_API_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/SWAGGER_API_AUDIT.md).

---

## 3. Environment, Observability & 4 Scenario Verification

- **Docker CPU (Previously `1132.84%`):** Cold-boot JVM startup across 7 Spring Boot containers caused the spike. Steady state (`Up 3 hours`): **`~43.7%` total CPU** across all `15/15` containers (`aura-loki 13.54%`, `aura-prometheus 10.06%`, `aura-tempo 5.03%`, `cinebook-auth-service 4.28%`, all others `<=2.13%`), **`~3.63 GiB / 7.755 GiB` RAM**. Note tight Windows host free RAM (`0.90 GB / 15.69 GB`).
- **Observability Stack:** Prometheus `8/8` targets `UP` (`3s` scrape for CineBook, `15s` Prometheus); Grafana `11.2.2` healthy (`database: ok`, anon dashboard API `401`); Loki `200 ready` (`cinebook-api-gateway` & `cinebook-catalog-service` streams verified `6h`, `cinebook-frontend` `1h`); Tempo `200 ready` (real non-Actuator distributed traces verified); Alloy `200 Alloy is ready.`; OTel Collector internal-only (`4317–4318`).
- **Scenario 1 (Customer uses CineBook):** Safe read-only requests hit `http://localhost/` (`200`), `/api/catalog/movies` (`200`, `683.5 ms`), `/api/catalog/movies?search=a` (`200`, `260.9 ms`), `/api/catalog/theaters` (`200`, `0` rows). Prometheus counters incremented (`api-gateway` `+5.0`, `catalog-service` `+3.0`), Tempo surfaced non-Actuator `api-gateway -> catalog-service` traces, FastAPI served filtered metrics & traces.
- **Scenario 2 (Service unavailable):** Verified via isolated unit/integration tests (`test_realtime_health_monitor.py`, `test_module02_service_health.py`). Live container stop was **not** executed without explicit approval.
- **Scenario 3 (HTTP 200 behavioral violation):** Verified via isolated negative fixture (`test_phase12c_07_workload_integration.py::test_negative_isolated_settlement_overpayment_triggers_aiops_pipeline` PASSED) and `test_real_data_fixes.py`. Live `aura_ops_ro_views` holds `11/11` views (`SELECT`-only grant for `aura_ops_ro`), currently `10` views `0` rows and `v_inv09_review_integrity` `total_reviews=0` (`cinebook_catalog.movie` also `0` rows).
- **Scenario 4 (Approval & simulated recovery):** Verified read-only on `AUTO_DETECTED` **`incident_id=10`** (`AUTO-E68F757C9E53`, `catalog-service`): linked to `1` anomaly → `11` evidence → `24` RCA → `5` diagnostic sessions → `17` recs → `17` approvals (`APPROVED`) → `16` `SIMULATION_ONLY` executions → `16` `SIMULATED_VERIFICATION` records (plus `+1` appended by `test_phase9_integration.py` during `task-1564`).

---

## 4. Automated Test & Hygiene Results (Reported Separately)

- **Targeted Fixes + Phase 4 (`task-1552`):** `12 passed, 1 warning` (`15.80s`).
- **Full Backend/Experiments/Research (`task-1564`):** **`133 passed, 6 failed, 1 warning` (`393.69s`)** — **all `6/6` failures are solely the pre-existing `audit_events` hash-chain fork (`intact: False`, `checked_count: 992`, `first_broken_id: 548`)**:
  - `test_phase12c_integration.py::test_live_phase12c_rca_consumes_real_invariant_evaluations`
  - `test_phase4_integration.py::test_live_full_telemetry_to_incident_persistence_workflow`
  - `test_phase6_integration.py::test_live_rca_analyze_real_incident_and_verify_persistence`
  - `test_phase7_integration.py::test_live_uncertainty_utilities_and_active_diagnostic_session`
  - `test_phase8_integration.py::test_live_fixture_behavioral_anomaly_incident_persistence_and_audit`
  - `test_phase9_integration.py::test_live_remediation_approval_simulation_verification_and_audit`
- **Frontend (`task-1577`):** **`19 passed (19)` Vitest (`51.26s`, `TEST_EXIT=0`)** + **`vite build` (`2,896` modules, `911.72 kB`, `31.42s`, `BUILD_EXIT=0`)**.
- **Code & API Parity:** `RUNTIME_MOCK_SCAN_HITS=0`; `API_JS_PATHS matched=79 unmatched=0`; `SECURITY_HYGIENE_OK (462 tracked files; 0 secret matches; .env.example clean)`.
- **Browser Check:** **`BLOCKED`** — Chrome `DevToolsActivePort` missing at `C:\Users\shivaji\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`; no screenshots fabricated.

---

## 5. Remaining Known Limitations & Manual Demo Steps

1. **5 Tracked Limitations:**
   - **Host RAM tight (`0.90 GB` free):** Docker steady-state CPU is healthy (`~43.7%`), but avoid running concurrent builds/ML training/extra stacks.
   - **Frontend & MySQL exporters:** `cinebook-frontend` (Nginx) and `cinebook-mysql` expose health (`UP` in `/services/health/live` & `/overview/summary`), while `/services/health/summary` (Prometheus-only evaluator) honestly returns `UNKNOWN` / `missing_evidence: ["prometheus_exporter"]`.
   - **10/11 behavioral rules `INSUFFICIENT_EVIDENCE`:** `aura_ops_ro_views` are live and isolated, but CineBook dev business tables currently contain `0` eligible records.
   - **Synthetic research benchmark:** Kept strictly separate in `experiments/` & `research/`; never mixed with live operational dashboards.
   - **Simulated recovery:** All executions remain `SIMULATION_ONLY` (`resolves_real_incident=False`).
   - **Minor scope note:** `GET /api/v1/services/health/summary` counts `active_incidents` where `status == "OPEN"` (includes `MANUAL_TEST`, excludes `INVESTIGATING`), whereas `GET /api/v1/overview/summary` tracks `active_operational` separately.
   - **Pre-existing `audit_events` fork:** `first_broken_id=548` (untouched; immutable `SELECT, INSERT` grant preserved).
2. **Manual Project Demo Procedure:**
   - Confirm backend (`http://127.0.0.1:8000/docs`) and frontend (`http://localhost:5173`) are running, sign in as `shivaji` (`ADMIN`) or `viewr` (`VIEWER`).
   - Walk through `System Overview` → `Service Health` → generate safe `GET http://localhost:8080/api/catalog/movies` traffic → inspect `Evidence Explorer` (real non-Actuator Tempo trace) → open `incident_id=10` across `Incident Monitoring`, `Anomaly Timeline`, `RCA`, `Active Diagnostics`, `Recommendations`, `Approval Center`, `Recovery Verification` (`SIMULATION_ONLY`), `Audit History`, and `User Management`.
   - *(Optional, manual approval only)* Stop one CineBook container (e.g., `booking-service`) in Docker Desktop to demonstrate `3s`-interval failure detection (`UP -> DOWN`) and restart it to demonstrate automatic recovery verification.

---

*Cross-references:* [SWAGGER_API_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/SWAGGER_API_AUDIT.md) · [PERFORMANCE_REPORT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PERFORMANCE_REPORT.md) · [DATABASE_COMPLETE_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/DATABASE_COMPLETE_AUDIT.md) · [FRONTEND_API_DATABASE_MAPPING.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/FRONTEND_API_DATABASE_MAPPING.md) · [BEHAVIORAL_LIVE_COVERAGE_REPORT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/BEHAVIORAL_LIVE_COVERAGE_REPORT.md) · [MISSING_IMPLEMENTATIONS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/MISSING_IMPLEMENTATIONS.md)
