# AURA-Ops — Changelog (`CHANGELOG.md`)

All notable engineering milestones across Phases 0–12C are recorded here.

---

## [0.12.13] — 2026-12-26 (Module 06 — Evidence Explorer Complete Full-Stack Integration)

### Added
- **Extended Evidence Backend (`evidence_repo.py`, `evidence_service.py`, `routes/evidence.py`, `schemas/evidence.py`):** Added `service_name` enrichment & `NEUTRAL` stance, concurrent-safe `IntegrityError` dedup on `uk_evidence_incident_hash`, `GET /api/v1/evidence/summary` (full-dataset KPIs & distributions), `/timeline` (unified chronological view across evidence/anomalies/invariants/probes/RCA/recovery), `/recovery-verification` (`SIMULATION_ONLY`), `/correlate/trace/{trace_id}` (DB + live Tempo spans + redacted Loki logs), `/export` (formula-safe CSV), and `/{evidence_id}/details` (JSON-encoded Grafana/Loki/Tempo deep links).
- **Evidence Explorer UI (`EvidenceExplorerPage.jsx`, `useEvidenceData.js`, `api.js`, `App.jsx`):** Sections A–G with 8 KPI cards, multi-criteria filter panel, 8 source tabs (`All`, `Metrics`, `Logs`, `Traces`, `Behavioral Invariants`, `Diagnostic Probes`, `Recovery Verification`, `Unified Timeline`), Evidence Details drawer, interactive trace/log correlation panel, 4 analytics charts, and `10s/20s` read-only polling.
- **Tests & Docs:** Added `tests/unit/test_module06_evidence_explorer.py`, `EvidenceExplorerPage` Vitest coverage, `docs/EVIDENCE_EXPLORER.md`, `docs/EVIDENCE_EXPLORER_VERIFICATION_REPORT.md`; updated `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Python full run (`task-676`): **`106 passed, 1 failed`** (`191.40s`) — `test_module06_evidence_explorer.py` passed; sole fail transient `test_live_telemetry_overview_and_mysql_parity` (`api-gateway.cpu_pct is None`). Separate re-check (`task-687`): **`2 passed`** (`9.88s`).
- Frontend (`task-675`): **`15 passed (15)` Vitest (`20.76s`)** + **`vite build` (`2,886` modules, `35.44s`, `BUILD_EXIT=0`)**.
- Security hygiene: **`SECURITY_HYGIENE_OK`** (`424` tracked files, `0` secret matches).
- Live API smoke tests verified exact parity with `aura_ops.evidence_references` (`148` rows, `147` available, `1` unavailable, `0` orphans) and live Tempo/Loki trace correlation.

---

## [0.12.12] — 2026-12-26 (Module 05 — Root-Cause Analysis Complete Full-Stack Integration)

### Fixed
- **`evidence_evaluator.py` operator precedence bug:** Parenthesized `(cand.cause_category == "DB_POOL_EXHAUSTION" and ("hikari" in mk or "db_pool" in mk))` so `"db_pool"` anomalies no longer match unrelated candidate categories.
- **`trace_analyzer.py` + `adapters/tempo.py` parallel span duration:** Added `start_ms`/`end_ms` to `SpanSummary` and merged overlapping child span intervals via `merge_intervals()` (fallback to sum only when timestamps are absent).
- **`schemas/rca.py` DTO mismatch:** Added optional `service_name`, `hop_distance`, `is_dependency_only`, and `belief_provenance` fields on `RootCauseCandidateDto`.

### Added
- **RCA Backend APIs (`rca_repository.py`, `rca_service.py`, `routes/rca.py`):** Added `GET /api/v1/rca/summary` (full-dataset KPIs), `GET /api/v1/rca/incidents` (enriched paginated selector), `GET /api/v1/rca/compare` (side-by-side run diff), `GET /api/v1/rca/incidents/{incident_id}/context` (read-only dashboard bundle w/ evidence by stance, diagnostic entropy, invariants, recommendations, `9n/18e` graph, Grafana deep link), and `GET /api/v1/rca/analyses/{analysis_id}/export?format=json|csv` (formula-safe CSV).
- **RCA Frontend (`RcaDashboardPage.jsx`, `useRcaData.js`, `api.js`, `App.jsx`):** Full Sections A–I dashboard with race-safe `AbortController` + sequence token incident switching, `10s` read-only polling (never auto-triggers `POST /rca/analyze`), honest `HEURISTIC_SCORE` vs `probability=N/A` display, `TIED`/`DEP-ONLY` badges, interactive `9n/18e` SVG dependency graph, tabbed evidence breakdown, Shannon entropy panel, structured facts-vs-hypotheses explanation, history comparison, RBAC gating, and JSON/CSV export.
- **Tests & Docs:** Added `tests/unit/test_module05_rca_dashboard.py` (`3/3`), `RcaDashboardPage` Vitest coverage, `docs/RCA_DASHBOARD.md`, `docs/RCA_INTEGRATION_VERIFICATION_REPORT.md`; updated `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Python suite (`task-621`): **`106 passed, 0 failed`** (`158.69s`).
- Frontend (`task-620`): **`14 passed (14)` Vitest (`10.40s`)** + **`vite build` (`2,884` modules, `10.00s`, `BUILD_EXIT=0`)**.
- Security hygiene: **`SECURITY_HYGIENE_OK`** (`424` tracked files, `0` secret matches).
- Live API smoke tests verified exact parity with `aura_ops` (`95` analyses, `24` incidents analyzed, `3,587` candidates, `147` available evidence refs).

---

## [0.12.11] — 2026-12-26 (Module 04 — Anomaly Timeline Complete Full-Stack Integration)

### Added
- **Extended Anomaly Repository & Schema (`anomaly_repo.py`, `schemas/anomaly.py`):** Added full-dataset `get_analytics()` (KPIs + `by_severity`, `by_detector`, `by_signal_type`, `by_service`, `by_metric`, hourly `trend`, `signal_breakdown`, `incident_association`), `service_names_map()`, extended `list_filtered()` (`signal_type`, `metric_or_event_key`, `has_incident`, `q`, `sort_by`, `sort_dir`), and optional `service_name` on `AnomalyDto`.
- **New REST APIs (`backend/app/api/routes/anomalies.py`):** `GET /api/v1/anomalies/analytics`, `GET /api/v1/anomalies/timeline` (allowlisted service/metric returning `400` on invalid, real Prometheus series with gaps preserved + DB markers + Grafana deep link), `GET /api/v1/anomalies/export` (formula-injection-safe CSV), and `GET /api/v1/anomalies/{anomaly_id}/details` (deviation, linked incident/evidence/RCA, bounded redacted Loki logs via `summary_redacted`, Tempo traces, Grafana link). Enriched list/service/detail responses with `service_name`.
- **Dedicated Frontend (`AnomalyTimelinePage.jsx`, `useAnomaliesData.js`, `api.js`, `App.jsx`):** Sections A–G with live/scheduler badges, `15m/30m/1h/6h/24h/7d/custom` ranges, RBAC `Run Detection` (`OPERATOR+`) / `Train Models` (`ADMIN`), CSV export, 8 KPI cards, interactive Recharts `LineChart` (`connectNulls={false}`) with clickable `ReferenceDot` markers, 6 analytics charts, Isolation Forest readiness table, filterable/sortable/paginated event table, and Anomaly Details drawer with incident/RCA cross-module navigation. Tiered `5s/10s/30s` polling with `AbortController`, visibility pause, focus refresh, and `401` halt (never auto-triggers detection/training).
- **Tests & Docs:** Added `tests/unit/test_module04_anomaly_timeline.py`, `AnomalyTimelinePage` Vitest coverage, `docs/ANOMALY_TIMELINE.md`, `docs/ANOMALY_TIMELINE_VERIFICATION_REPORT.md`; updated `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Python suite (`task-501`): **`103 passed, 0 failed`** (`226.99s`).
- Frontend (`task-500`): **`13 passed (13)` Vitest (`37.19s`)** + **`vite build` (`2,882` modules, `38.11s`, `BUILD_EXIT=0`)**.
- Security hygiene: **`SECURITY_HYGIENE_OK`** (`424` tracked files, `0` secret matches).
- Live API smoke tests against `http://127.0.0.1:8000` verified `200`/`400`/`401`/`404` contracts and exact parity with MySQL (`56` anomalies, `16` behavioral, `40` metric, `56` linked to incidents).

---

## [0.12.10] — 2026-12-26 (Module 03 — Incident Monitoring Complete Full-Stack Integration)

### Added
- **Extended Incident Repository & Service (`incident_repo.py`, `incident_service.py`):** Added text search (`q`), date-range (`start_utc`/`end_utc`), sorting (`sort_by`/`sort_dir`), zero-N+1 `batch_enrichment_maps` (`service_name`, `evidence_count`, `has_rca`), `get_summary` (full-dataset KPIs + 6 chart datasets + honest `mttr_seconds`), `get_timeline`, `get_incident_details` (13-tab context), and formula-safe CSV `export_csv`.
- **New REST APIs (`backend/app/api/routes/incidents.py`):** `GET /api/v1/incidents/summary`, `/export`, `/{id}/timeline`, `/{id}/details`; enriched `GET /api/v1/incidents`.
- **Dedicated Frontend (`IncidentMonitoringPage.jsx`, `useIncidentsData.js`):** 6 KPI cards, 6 Recharts panels, search/service/severity/status/source/date filters, server pagination, CSV export, 13-tab lazy-loaded Incident Details with RBAC transition buttons, `5s` list / `15s` summary polling, backend-unavailable alert, and exact `incident_id` cross-module navigation (removed hardcoded `10` default).
- **Fixed:** Reopening a `RESOLVED`/`CLOSED` incident to `INVESTIGATING` now clears `resolved_at`.
- **Docs:** Created `INCIDENT_MONITORING.md`, `INCIDENT_LIFECYCLE.md`, `INCIDENT_MONITORING_VERIFICATION_REPORT.md`; updated `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

---

## [0.12.9] — 2026-12-26 (Module 02 — Service Health Complete Full-Stack Integration)

### Added
- **New Per-Service APIs (`backend/app/api/routes/services.py`):** `GET /api/v1/services/{service_id}/health` (lightweight cached single-service snapshot + `potential_impact`) and `GET /api/v1/services/{service_id}/history` (real persisted `SERVICE_HEALTH_CHANGED` transitions from `audit_events`, zero fabricated uptime).
- **Enriched `GET /api/v1/services/{service_id}/details`:** Added `health_live`, `dependency_health` (upstream/downstream live statuses + `potential_impact`), `health_history`, dynamic `step_sec`, and deep-linked `grafana_url` (`var-service`, `from`, `to`).
- **Enhanced `ServiceHealthPage.jsx`:** Column sorting, `MeterBar` Service Cards (CPU/Memory bars, Req/s, P95, Err %, Incidents), `Table`/`Cards`/`Graph` toggle, selected node info strip beneath the 9-node/18-edge graph, `5m/15m/30m/1h/6h/24h` time range selector, live dependency health badges, incident-ID deep link, redacted log text search, slow-trace indicator (`>= 500 ms`), and real Health History transition table.
- **Tiered Polling:** Reuses shared `3s` `useLiveHealth` hook (zero duplicate background jobs) + `15s` grouped summary refresh on `services` page.
- **Docs:** Created `SERVICE_HEALTH_ARCHITECTURE.md`, `SERVICE_HEALTH_API.md`, `SERVICE_HEALTH_DATA_MAPPING.md`, `SERVICE_HEALTH_PERFORMANCE.md`; updated `MODULE_02_SERVICE_HEALTH_AUDIT.md`, `SERVICE_HEALTH_VERIFICATION.md`, `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

---

## [0.12.8] — 2026-12-26 (Module 01 — System Overview Complete Full-Stack Integration)

### Added
- **Modular Overview API (`backend/app/services/overview_service.py`, `backend/app/api/routes/overview.py`):** `GET /api/v1/overview/summary` (`71 ms`, exact SQL aggregates) and `GET /api/v1/overview/activity` (`72 ms`, joined `service_name` & `RemediationAction` fields).
- **Tiered Frontend Polling (`frontend/src/hooks/useOverviewData.js`):** Decoupled `10s` summary/activity, `15s` performance metrics (`30s` cached Loki errors), paired with `3s` `useLiveHealth` (`AbortController`, visibility pause, focus refresh, `401` halt, backend-unreachable banner).
- **Complete 9-Section `OverviewPage`:** 8 clickable KPI cards (`Total`, `Healthy`, `Down`, `Degraded`, `Active Incidents`, `Anomalies`, `Behavioral Coverage`, `Pending Approvals`), `5m/15m/30m/1h/6h/24h` time ranges, deep-linked Grafana URL (`var-service`, `from/to`), 6 Recharts panels with legends, enriched Service Health Matrix (`Error %`, `Last Checked`, `View Details`), Recent Incidents, Recent Anomalies, 8 System Dependencies, Pending Approvals, and latest 5 redacted Loki errors (`UP` / `UNAVAILABLE` / `QUERY_FAILED`).
- **Docs:** Created `SYSTEM_OVERVIEW_ARCHITECTURE.md`, `SYSTEM_OVERVIEW_DATA_MAPPING.md`, `SYSTEM_OVERVIEW_API.md`, `SYSTEM_OVERVIEW_PERFORMANCE.md`; updated `MODULE_01_SYSTEM_OVERVIEW_AUDIT.md`, `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Improved
- Optimized `TelemetryService.get_overview()`: parallelized dependency probes + keep-alive Grafana client, added grouped `error_ratio_pct` and `heap_pct` to `service_matrix`, added `30s` Loki error cache; cold latency improved **`2,113 ms` → `~1,382 ms`** (`13` PromQL calls vs `~29` previously).

### Verified
- Live Tempo distributed trace verified (`7aa3a8c23859e68eb267e807a3633bda`: `api-gateway` → `catalog-service`, `99 ms`, `GET /api/catalog/movies -> 200`).
- Live Prometheus `3s` scrape accurately caught 3 stopped containers (`booking-service`, `notification-service`, `payment-service`, `Exited (143)`) while 4 running services scraped in `0.009s`.
- Frontend Vitest: **`10/10` passed** (`npm test -- --run`, `1.63s`); production build: **`2,878` modules (`exit 0`)**.

---

## [0.12.7] — 2026-12-26 (Real-Time Service Health Monitoring & Automatic Dashboard Updates)

### Added
- **Backend Real-Time Health Monitor:** [realtime_health_monitor.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/realtime_health_monitor.py) (`RealtimeHealthMonitor`, `3s` non-overlapping `asyncio.Lock` loop, `failure_threshold=2`, `recovery_threshold=2`, `stale_after_sec=15s`, scrape timestamp deduplication, MySQL outage queue/reconciliation, deduplicated `AUTO_DETECTED` availability incidents, immutable `SERVICE_HEALTH_CHANGED` audit events).
- **Live Health Endpoint:** `GET /api/v1/services/health/live` (auth `VIEWER+`, `<1 ms` cached snapshot, AURA-Ops dependencies incl. Alloy & OTel Collector, verified graph `impact_map`, `recent_transitions`).
- **Prometheus Adapter & Config:** Added `get_targets_details()` with RFC3339 `lastScrape` parsing; hot-reloaded `mycinebook-services` scrape interval from `15s/5s` to `3s/2s` (`POST /-/reload`, zero Docker restart).
- **Frontend Live Updates:** Added `useLiveHealth` hook (`3s` poll, `AbortController`, visibility pause, focus refresh, `401` halt, exponential backoff, seeded deduplicated notifications) and `LiveHealthToasts`; wired into `App.jsx`, `OverviewPage`, `ServiceHealthPage`, and dependency graph (`POTENTIAL_IMPACT` dashed amber ring).
- **Optional Additive Migration:** [0008_realtime_service_health.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/migrations/versions/0008_realtime_service_health.py) (unapplied pending DBA credentials; runtime respects least-privilege `aura_ops_app`).
- **Docs:** Created `REAL_TIME_SERVICE_HEALTH.md`, `SERVICE_HEALTH_STATE_MACHINE.md`, `SERVICE_FAILURE_DETECTION_REPORT.md`; updated `API_SPECIFICATION.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Targeted Python suite: **`21 passed, 0 failed`** (`test_realtime_health_monitor.py` `10/10`, `test_module02_service_health.py` `2/2`, `test_module01_system_overview.py` `2/2`, `test_health.py` `7/7`).
- Frontend: **`9/9` Vitest (`815ms`)** + **`vite build` (`2,877` modules, `12.19s`, `RC=0`)**.

---

## [0.12.6] — 2026-12-26 (Phase 12F — Security Hardening Audit, CI/CD, QA & Release Readiness)

### Added
- **CI/CD Workflows (`.github/workflows/`):** `backend-ci.yml`, `frontend-ci.yml`, `research-ci.yml`, `security-ci.yml` (`contents: read`, zero auto-deploy, `YAML_RC=0`).
- **Security & Lint:** `scripts/security_hygiene_check.py` (`SECURITY_HYGIENE_OK`, `292` files, `0` secret matches) and `frontend/eslint.config.js`.
- **Docs:** Created `FINAL_SECURITY_AUDIT.md`, `BACKUP_AND_RESTORE.md`, `CI_CD.md`, `FRONTEND_TESTING.md`, `BROWSER_E2E_REPORT.md`, `PERFORMANCE_REPORT.md`, `FINAL_REGRESSION_REPORT.md`, `RELEASE_READINESS.md`, `KNOWN_LIMITATIONS.md`, `PHASE_12F_VERIFICATION_REPORT.md`; updated `ADR-008` (kept `Proposed`), `MASTER_COMPLETION_TRACKER.md`, `REQUIREMENTS_TRACEABILITY_MATRIX.md`, `PROJECT_CONTEXT.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Final single-shot Python suite (`task-2532`): **`89 passed, 0 failed, 0 skipped` (`203.86s`, `RC=0`)**; `compileall` `RC=0`; `/health/live` `182.1 ms`; `/health` `1,970.02 ms` (all 4 deps `ok`); `18` `aura_ops` tables (`alembic=0007_phase12b_auth_users`).
- Frontend (`task-2491`): **`4/4` Vitest (`19.94s`)** + **`vite build` (`2,874` modules, `18.56s`, `RC=0`)**.

---

## [0.12.5] — 2026-12-26 (Phase 12E — Scientific Evaluation, Baselines & Ablations)

### Added
- **Research Packages (`research/`):** Added `datasets/` (`validator.py`, `non_circular_generator.py`), `baselines/rca_baselines.py` (`B1–B5` + `AURA_OPS_FULL`), `ablations/ablation_runner.py` (`A1–A7`), `statistics/tests.py` (Holm-Bonferroni, exact McNemar, Cohen's `d`, rank-biserial `r`), `visualization/svg_charts.py` (academic Okabe-Ito vector SVGs), `evaluation/{detection_eval,active_obs_eval,behavioral_eval,remediation_eval,phase12e_runner}.py`, and `tests/test_phase12e_research.py` (`5/5` passed).
- **Artifacts Generated:** `research/results/phase12e_full_evaluation.json`, `8` CSV tables in `research/tables/`, and `15` academic vector SVGs (`fig01`–`fig15`) in `research/figures/`. Historical `RUN-A6592069.*` & `phase12_evaluation.json` preserved untouched.
- **Docs:** Created `RESEARCH_QUESTIONS.md`, `RESEARCH_METHODOLOGY.md`, `BASELINE_COMPARISON.md`, `ABLATION_STUDY.md`, `STATISTICAL_ANALYSIS.md`, `RESEARCH_LIMITATIONS.md`, `REPRODUCIBILITY.md`, `PHASE_12E_VERIFICATION_REPORT.md`; updated `RESEARCH_NOVELTY.md`, `MASTER_COMPLETION_TRACKER.md`, `REQUIREMENTS_TRACEABILITY_MATRIX.md`, `PROJECT_CONTEXT.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Verified
- Single-shot Python suite (`task-2473`): **`89 passed, 0 failed, 0 skipped` (`205.53s`, `RC=0`)**.
- Frontend (`task-2491`): **`4/4` Vitest (`19.94s`)** + **`vite build` (`2,874` modules, `18.56s`, `RC=0`)**.
- Honest verdict: `RQ1=INCONCLUSIVE` (zero Holm-Bonferroni sig pairs under non-circular mismatched world), `RQ2–RQ5=PARTIALLY_SUPPORTED`.

---

## [0.12.4] — 2026-12-26 (Phase 12D — Genuine RCA Integration & Zero-Leakage Experiments)

### Added
- **Modular Experiment Suite (`experiments/`):** Added isolated label store (`config/labels.py`), Pydantic v2 `extra="forbid"` schemas (`config/phase12d_schema.py`), label-free `F01–F12` inputs (`scenarios/phase12d_inputs.py`), raw Prom/Loki/Tempo/Invariant fixtures (`fixtures/telemetry_fixtures.py`), 6 adapters (`adapters/` using `httpx.MockTransport` over real Phase 4 adapters), 4 evaluators (`evaluation/` incl. tie-aware fractional mid-rank), `runners/workload_runner.py` (`F01` warm-up + steady-state), `runners/restoration_checker.py`, minimal isolated Compose file (`compose/docker-compose.isolated-exp.yml`, `EXP_COMPOSE_RC=0`), and `tests/test_phase12d_experiments.py` (`6/6` passed).
- **Separate Datasets (`P12D-D6A7A639`):** Exported `P12D-D6A7A639_live.{json,csv}` (`F01`: `8` warm-up + `24` steady GETs, `0` errors, `0` false alerts, `INV-06=PASSED`, `RESTORED_VERIFIED`) and `P12D-D6A7A639_replay.{json,csv}` (`F02–F12`: genuine `ranker-v1.1`/`v1.0` ranks, `F10` `4.5→1.5`, `F11` `5.0→1.0`, `F04`/`F08` active-probe uplift to `1.0`, honest `F07` miss `3.0` and `F12` `UNKNOWN_CAUSE` `26.5`). Preserved `RUN-A6592069.*` untouched.
- **Docs:** Created `PHASE_12D_VERIFICATION_REPORT.md`, `EXPERIMENT_DATASET.md`, `FAULT_SCENARIOS.md`, `GROUND_TRUTH_VALIDATION.md`, `EXPERIMENT_RESULTS.md`; updated `EXPERIMENT_PLAN.md`, `EXPERIMENT_SAFETY.md`, `MASTER_COMPLETION_TRACKER.md`, `REQUIREMENTS_TRACEABILITY_MATRIX.md`, `PROJECT_CONTEXT.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`.

### Fixed & Verified
- Removed residual leakage in legacy `experiment_runner.py` (`sc.ground_truth_fault` in `F02–F09` remediation & hardcoded `rca_ground_truth_rank=1` in `F12`).
- Fixed replay evaluation clock (`now_utc`) in `invariant_adapter.py`, exact float belief preservation in `diagnostics_adapter.py`, and `DetectionResult` / `BusinessObservation` field bindings.
- Restarted externally stopped `cinebook-auth-service` (`Exited 143` at `06:14:23Z`), restoring `15/15` containers & `8/8` targets `up`.
- **Single-shot verification:** Python **`84 passed, 0 failed, 0 skipped` (`231.51s`, `task-2373`)**; Frontend **`4/4` Vitest (`11.81s`)** + **`vite build` (`2,874` modules, `9.86s`, `task-2394`)**; browser check confirmed `:9090`, `:8000/docs`, `:3000`, `:5173`.

---

## [0.12.3-prep] — 2026-12-26 (Phase 12C Final Checks & Phase 12D Preparation)

### Validated & Planned
- **RO Evidence SQL (`12C-06`, NOT executed):** Validated [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql) against live MySQL `information_schema.COLUMNS` (`TOTAL_MISSING_REFS = 0`, `aura_ops_ro` / `aura_ops_ro_views` both `0`). Fixed 4 real schema bugs: added `v_inv01_orphan_seat_locks`, cast `bit(1)` `is_active` columns, preserved raw `varchar(20)` `movie.duration`, and replaced `CROSS JOIN commission_config` with scalar subquery + `gross_booking_sales`. Rewrote `docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md` with full 11-invariant mapping table and instant rollback SQL.
- **Security Hardening Review (`12C-01`, NOT applied):** Documented all 8 `0.0.0.0`/`[::]` → `127.0.0.1` bindings, CSPRNG 16+ char `aura_ops_app` password rotation runbook (zero secrets printed), and rollback procedure inside `docs/PHASE_12C_VERIFICATION_REPORT.md`.
- **Phase 12D Planning (PLAN ONLY — zero `experiments/` edits):** Created `docs/PHASE_12D_IMPLEMENTATION_PLAN.md` and `docs/EXPERIMENT_SAFETY.md`; identified residual leakage in `experiments/runners/experiment_runner.py` (`F12` line `252` hardcoded `rca_ground_truth_rank=1` and line `141` `sc.ground_truth_fault` passed into `recommend_recovery()`).
- **Verification:**
  - Single-shot Python suite (`task-2174`): **`77 passed, 1 failed, 0 skipped` in `293.94s`** — Loki `6h` label test **PASSED** inside combined run; sole failure was transient `HTTP 503` on `GET http://127.0.0.1:3100/ready` (`test_live_health_and_least_privilege_mysql`), while both `aura-loki` and `aura-tempo` later returned `200 ready`.
  - Frontend (`task-2196`): **`4/4` Vitest (`31.42s`, `RC=0`)** + **`vite build` (`2,874` modules, `18.85s`, `RC=0`)**.
  - Host resource snapshot (`2026-12-26`): `15.69 GB` RAM (`0.49 GB` free), `15/15` containers `Up` (`3,504.45 MiB` RSS, `7.602 GiB` Docker ceiling), `67.24 GB` disk free; optional exporter profile kept stopped.

---

## [0.12.3] — 2026-12-25 (Phase 12C — Behavioral Integration & Observability Completion)

### Added
- **RCA Behavioral Integration (`12C-02`):** Wired `map_evaluation_rows_to_rca_evidence()` into `IncidentAnalyzer`, `CandidateGenerator`, `EvidenceEvaluator`, `RankingEngine` (`ranker-v1.1`, preserving `ranker-v1.0` comparison baseline), `RcaEngine`, and `RcaService` (deduplicated, `is_symptom_only=True`, all 4 stances preserved).
- **Active Diagnostics Behavioral Probes (`12C-03`):** Added `ProbeRegistry.with_behavioral_probes()` (`9` read-only probes; default `ProbeRegistry()` stays `6`), `BEHAVIORAL_API` eligibility + non-positive cost + rate-limit enforcement, preserving `LIKELIHOOD_UNAVAILABLE` honestly.
- **Invariant Scheduler (`12C-04`):** Implemented `InvariantScheduler` with overlap lock, MySQL `GET_LOCK`/`RELEASE_LOCK`, bounded timeout, exponential backoff + auto-pause (`max_consecutive_errors=5`), `deque(maxlen=25)` history, `INVARIANT_SCHEDULER_CYCLE` audit records, and `GET /api/v1/invariants/scheduler/status`.
- **Optional Hardening & Exporters (`12C-01`, `12C-06`, `12C-07`):** Created `docker-compose.loopback.override.yml`, `observability/sql/ro_evidence_views_proposal.sql` (verified against `information_schema.COLUMNS`, NOT executed pending approval), `observability/exporters/nginx-status.conf`, and optional internal-only `profiles: ["exporters"]` in `observability/compose.observability.yml` (both validated `RC=0`).
- **Docs & Tests:** Added `MASTER_COMPLETION_TRACKER.md`, `BEHAVIORAL_INTEGRATION.md`, `INVARIANT_SCHEDULER.md`, `PHASE_12C_VERIFICATION_REPORT.md`, 5 Phase 12C unit tests, 2 live integration tests, and 1 Vitest assertion for honest `UNKNOWN` health rendering.

### Fixed
- Fixed unlinked `INSUFFICIENT_EVIDENCE` sweeps masking directly linked `FAILED` invariant rows in `IncidentAnalyzer` / `EvidenceEvaluator`.
- Fixed loop-variable reuse bug in `RankingEngine.rank()` that caused serialized evidence lists to come from the final loop bundle.
- Updated `OverviewPage` & `Badge.jsx` so `UNKNOWN` services are never displayed ambiguously as healthy.
- Fixed Loki label-window test assumption in `tests/observability/test_observability_e2e.py` (explicit `6h` window).
- **Verification:** `77/78` single-shot Python (`task-2079`, `198.67s`) + `1/1` targeted Loki rerun (`task-2088`, `2.95s`); `4/4` Vitest (`21.53s`) + `vite build` (`2,874` modules, exit code `0`).

---

## [0.12.2] — 2026-12-25 (Phase 12B — Auth, Security, Containment & Frontend Tests)

### Added
- **Interactive Authentication & RBAC:** Installed `argon2-cffi 25.1.0`; added Alembic `0007_phase12b_auth_users` (`aura_ops_users`, `revoked_tokens`; **`18` tables** in `aura_ops`), `core/passwords.py`, `core/rate_limit.py` (`HTTP 429`), `routes/auth.py` (`HttpOnly; SameSite=Strict` cookie + `X-CSRF-Token` + `jti` revocation), `routes/users.py` (`ADMIN`-only), and `backend/scripts/create_admin.py` (no hardcoded passwords).
- **Frontend Auth & Testing:** Built `LoginPage.jsx` & `UsersPage.jsx`; removed `localStorage` JWT storage from `api.js`; updated `App.jsx` header with username, role badge & Logout; added Vitest + React Testing Library (`npm test`: `3/3` passed, `vite build`: `2,874` modules).

### Fixed
- **Containment:** Removed hardcoded `rca_top_candidate` / `rca_ground_truth_rank=1` in `experiments/runners/experiment_runner.py` and preserved `RUN-A6592069` with `RUN-A6592069_VALIDITY_NOTICE.json`.
- **Frontend & Test Fixes:** Fixed `/health/ready → /health`, `/api/v1/audit/verify → /api/v1/audit/verify-chain`, `chainStatus.valid → .intact`, and Tempo E2E poll race condition.
- **Verification:** Single-execution Python regression **`71/71` PASSED (`283.22s`, exit code `0`)**; created `docs/PHASE_12B_VERIFICATION_REPORT.md`.

---

## [0.12.0] — 2026-12-25 (Phase 12 — Scientific Research Evaluation & Baseline Comparison)

### Added
- **Research Evaluation Package (`research/`):** Implemented `evaluation/metrics.py` (zero-denominator-safe binary metrics, MRR tie handling, Brier score, relative entropy reduction), `evaluation/statistical_analysis.py` (descriptive stats, paired bootstrap 95% CIs, Wilcoxon signed-rank test), `evaluation/benchmark_runner.py` (`N=30` paired synthetic trials across all 7 active observability strategies), and `tests/test_research_evaluation.py` (`3/3` passed).
- **Artifacts Generated:** `research/results/phase12_evaluation.json`, `research/tables/active_observability_comparison.csv`, and vector SVG figures `research/figures/active_obs_{mrr,entropy_reduction,cost}.svg`.
- **Verification Report:** Created `docs/PHASE_12_VERIFICATION_REPORT.md` with honest statistical & threats-to-validity reporting.

---

## [0.11.0] — 2026-12-25 (Phase 11 — Integration Testing & Controlled Fault Experiments)

### Added
- **Modular Experiment Framework (`experiments/`):** Created `config/schema.py` (typed `ExperimentScenario`, `ResourceLimits`, `ExperimentResultRecord`), `scenarios/catalog.py` (`F01`–`F12` with strict non-destructive classification), `runners/experiment_runner.py` (JSON/CSV export), and `tests/test_experiments_framework.py` (`2/2` passed).
- **Controlled Experiment Run (`RUN-A6592069`):** Executed `F01` (`LIVE_ISOLATED` read-only baseline, `0` errors, `INV-06` `PASSED`) and `F02`–`F12` (`FIXTURE_BASED`/`SIMULATED`, preserving detector disagreements on `F03`/`F07`, `BEHAVIORAL_ANOMALY` on `F10`/`F11`, and `ΔH=1.967523` bits on `F12`).
- **Verification Report:** Created `docs/PHASE_11_VERIFICATION_REPORT.md`.

---

## [0.10.0] — 2026-12-25 (Phase 10 — React Monitoring Dashboard)

### Added
- **12-View React Dashboard (`frontend/`):** Built responsive dark-mode SRE dashboard using React 18, Vite 5, `lucide-react`, and `recharts` covering System Overview, Service Health, Incident Monitoring, Anomaly Timeline, Root-Cause Analysis, Evidence Explorer, Active Diagnostics (entropy reduction chart), Behavioral Validation (`INV-01`–`INV-11`), Recovery Recommendations (`SIMULATION_ONLY`), Approval Center, Recovery Verification, and Audit History (SHA-256 chain check).
- **Documentation:** Added `docs/DASHBOARD.md`.

---

## [0.9.0] — 2026-12-25 (Phase 9 — Safe & Progressive Remediation, SIMULATION_ONLY)

### Added
- **Remediation Engine (`backend/app/remediation/`):** Implemented `action_registry.py` (9 declarative `SIMULATION_ONLY` actions), `risk_assessment.py`, `blast_radius.py` (NetworkX bounded 2-hop traversal), `safety_policy.py` (16-gate default-deny), `recommendation_engine.py`, `approval_engine.py` (bound SHA-256 hash, TTL, separation of duties), `simulation_engine.py` (6 deterministic scenarios), `verification_engine.py` (`invariants_passed=None` when RO DB unavailable), `rollback_engine.py`, and `evaluation.py`.
- **Database Migration (`0006_phase9_remediation`):** Added `remediation_actions`, `recovery_approvals`, `recovery_executions`, and `recovery_verifications` (**16 tables** in `aura_ops`) with least-privilege grants for `aura_ops_app`.
- **REST APIs (`backend/app/api/routes/remediation.py`):** 11 routes under `/api/v1/remediation`, `/api/v1/approvals`, and `/api/v1/verification` with RBAC (`VIEWER`/`OPERATOR`/`APPROVER`/`ADMIN`), idempotency, and audit hash-chain logging.
- **Verification & Docs:** Full Phase 3–8 regression **`55/55` PASSED** (`task-1429`, `189.75s`) + Phase 9 **`6/6` PASSED** (`6.99s`) = **`61/61` tests**; created `docs/REMEDIATION_ENGINE.md` and `docs/PHASE_9_VERIFICATION_REPORT.md`.

---

## [0.8.1] — 2026-12-25 (Phase 8 Final Live Integration & Verification)

### Fixed
- **MySQL `audit_events.outcome` Length Fix:** Mapped `"INSUFFICIENT_EVIDENCE"` (21 chars) to compact `"INSUFF_EVID"` for `VARCHAR(16)` `audit_events.outcome` in `InvariantService` while preserving the full `"evaluation_status"` inside `metadata` (zero schema change to append-only `audit_events`).

### Verified
- All `15/15` Docker containers `Up`; `8/8` Prometheus targets `UP`; Alembic `0005_phase8_invariants` applied (`12` tables, zero `cinebook_*` grants on `aura_ops_app`).
- Live benchmark (`task-1407`): `INV-06` `PASSED` (`HTTP 404`), `INV-08`/`INV-09` & `8` `RO_DB_VIEW` invariants honestly `INSUFFICIENT_EVIDENCE`, batch `4,959.2 ms`, RSS `46.2 MB`.
- Created `docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md` (proposal only) and `docs/PHASE_8_VERIFICATION_REPORT.md`.
- Regression: `54/55` in `task-1408` + `2/2` P8 live fix in `task-1415` (`14.91s`, exit code `0`).

---

## [0.8.0] — 2026-12-25 (Phase 8 — Behavioral Invariant-Based Observability)

### Added
- **Modular Invariant Engine (`backend/app/invariants/`):** Implemented `base.py`, `definitions.py` (11 verified Phase 0 invariants `INV-01`–`INV-11`), `registry.py`, `condition_evaluator.py` (allowlisted declarative operators — zero `eval()`/`exec()`/SQL), `temporal_validator.py` (grace periods, staleness, duplicate suppression), `result_classifier.py` (`BEHAVIORAL_ANOMALY` vs `COMBINED_ANOMALY` vs `OPERATIONAL_ANOMALY`), `evidence_collector.py` (strictly read-only; zero direct SQL to `cinebook_*`), `invariant_engine.py`, `rca_integration.py` (deduplicated symptom-only evidence), `diagnostics_integration.py` (3 read-only behavioral probes; honest `LIKELIHOOD_UNAVAILABLE`), and `evaluation.py`.
- **Database & REST APIs:** Added `BehavioralInvariant` & `InvariantEvaluation` models, Alembic migration `0005_phase8_invariants.py`, `InvariantService` (incident/anomaly/evidence creation with cooldown deduplication & audit hash chain), and 9 `/api/v1/invariants` routes with RBAC.
- **Tests & Docs:** Added `tests/unit/test_phase8_invariants_unit.py` (6 comprehensive tests covering HTTP 200 + normal infra + missing booking record, temporal/missing/stale/pending/disabled/duplicate states, RCA, active diagnostics, dedup, audit, and RBAC); created `docs/BEHAVIORAL_INVARIANTS.md`.

---

## [0.7.1] — 2026-12-24 (Phase 7 Final Stabilization & Research Validation)

### Fixed
- **Empty `feature_order` Guard:** Fixed `backend/app/detection/feature_extractor.py:211` (`TypeError: unbound method set.intersection() needs an argument` when `feature_order=[]`); added `test_build_feature_matrix_empty_feature_order`.
- **Deterministic Trace & Log Correlation:** Upgraded `test_tempo_distributed_trace_and_log_correlation` to inject a unique W3C `traceparent` header and poll Tempo directly via `GET /api/traces/{trace_id}` (eliminates `/api/search` indexing lag, Actuator noise, and clock skew); bounded Loki MDC check to `24h` with strict 32-hex `trace_id=` / 16-hex `span_id=` regex verification.
- **Phase 4 Integration Test Resilience:** Added bounded `4 × 5s` scrape polling for Prometheus `http_requests_total` and bounded `24h` Loki window documenting Spring Boot boot-only `DispatcherServlet` INFO logging.

### Verified
- Reconciled exact pytest inventory: **`47` tests** (`31` unit + `2` smoke + `14` live integration/E2E).
- Independently recomputed `DIAG-8569EA6B0426` math (`22` distinct candidates, `H0=4.382029` → `4.167386` → `3.991870`, max diff `6.5e-7`).
- Documented `11.00×` ordinal-prior vs. resource-normalized cost scale difference in `docs/PROBE_COST_MODEL.md`.
- Added `test_diagnostics_registry_all_read_only_and_dry_run_safety`; full regression suite passed **`47/47` in `157.38s` (exit code `0`)**.
- Created `docs/PHASE_7_VERIFICATION_REPORT.md`.

---

## [0.7.0] — 2026-12-24 (Phase 7 — Uncertainty-Guided Active Observability Complete)

### Added
- **Phase 6 Cross-Process RCA Concurrency Fix:** Added `SELECT ... FOR UPDATE` on the parent `incidents` row inside the short DB write transaction (external telemetry stays unlocked) plus bounded `IntegrityError` retry in `RcaService` — verified via real two-subprocess test.
- **Active Observability Engine (`backend/app/diagnostics/`):** Implemented `belief_estimator.py` (`PRIOR_BASED` / `HEURISTIC`), `entropy.py` (Shannon entropy, normalized entropy, top-two margin), `probe_base.py`, `probe_registry.py` (6 strictly read-only probes), `outcome_model.py` (`EXPERT_PRIOR` likelihoods), `information_gain.py` ($IG(q)$), `cost_estimator.py`, `eligibility.py`, `probe_selector.py` ($\text{Utility}(q) = IG(q)/\text{Cost}(q)$), `probe_executor.py`, `belief_updater.py` (Bayesian update allowing entropy increases), `stopping_policy.py`, and `evaluation.py` (Brier score & multi-strategy summaries).
- **Database Migration (`0004_phase7_diagnostics`):** Added `diagnostic_sessions` and `probe_executions` tables (10 total tables in `aura_ops`) with least-privilege grants for `aura_ops_app`.
- **REST APIs (`backend/app/api/routes/diagnostics.py`):** Added `/api/v1/diagnostics/probes`, `/incidents/{id}/uncertainty`, `/utilities`, `POST /evaluate`, `POST /run`, `/sessions/{session_id}`, and `/incidents/{id}/history`.
- **Tests & Docs:** Added `tests/unit/test_phase7_diagnostics_unit.py` (7 tests) and `tests/integration/test_phase7_integration.py` (2 live tests incl. cross-process concurrency); created `docs/ACTIVE_OBSERVABILITY.md`, `docs/UNCERTAINTY_ESTIMATION.md`, `docs/INFORMATION_GAIN.md`, `docs/PROBE_REGISTRY.md`, `docs/PROBE_COST_MODEL.md`, `docs/DIAGNOSTIC_SAFETY.md`.

---

## [0.6.0] — 2026-12-24 (Phase 6 — Evidence-Supported Root-Cause Analysis Complete)

### Added
- **Dependency Graph (`networkx 3.7`):** Implemented directed `ServiceDependencyGraph` (`graph-v1.0`, `9` nodes, `18` verified edges, logical MySQL schemas, cycle-safe BFS/paths covering `catalog ↔ booking`, runtime trace edge annotation).
- **RCA Engine (`backend/app/rca/`):** Implemented `temporal_correlation.py` (`ONLINE` no-leakage / `RETROSPECTIVE`), `incident_analyzer.py`, `metric_analyzer.py`, `log_analyzer.py` (stack-trace dedup), `trace_analyzer.py` (Actuator filtered, parallel interval merge), `candidate_generator.py` (11 categories incl. `UNKNOWN_CAUSE`), `evidence_evaluator.py` (`SUPPORTING`/`CONTRADICTING`/`MISSING`/`NEUTRAL`), `ranking_engine.py` (`ranker-v1.0`, deterministic heuristic scores with ties & `INSUFFICIENT_EVIDENCE`), `explanation_generator.py`, `evaluation.py`, and `rca_engine.py`.
- **Database Migration (`0003_phase6_rca`):** Created versioned `rca_analyses` and `root_cause_candidates` tables (`probability = NULL` reserved for Phase 7) with least-privilege grants for `aura_ops_app`.
- **REST APIs (`backend/app/api/routes/rca.py`):** Implemented `/api/v1/rca/analyze/{incident_id}`, `/incidents/{id}`, `/candidates`, `/evidence`, `/history`, and `/analyses/{analysis_id}` with inflight concurrency protection and audit logging.
- **Tests & Docs:** Added `tests/unit/test_phase6_rca_unit.py` (6 tests) and `tests/integration/test_phase6_integration.py` (1 live test) — **`36/36` regression tests passing**; created `docs/ROOT_CAUSE_ANALYSIS.md`, `docs/SERVICE_DEPENDENCY_GRAPH.md`, `docs/EVIDENCE_CORRELATION.md`, `docs/RCA_SCORING.md`.

---

## [0.5.0] — 2026-12-24 (Phase 5 — Intelligent Anomaly Detection Engine Complete)

### Added
- **ML Dependencies (`backend/.venv`):** Installed binary wheels `numpy 2.5.5`, `scipy 1.18.1`, `scikit-learn 1.10.0` (compatible with Python `3.14.3`).
- **Detection Pipeline (`backend/app/detection/`):** Implemented `base.py`, `data_quality.py`, `feature_extractor.py`, `baseline.py`, `threshold_detector.py`, `zscore_detector.py`, `isolation_forest.py`, `severity.py`, `scoring.py`, and `detector_engine.py`.
- **Database Migration (`0002_phase5_anomalies`):** Added `anomalies` table in isolated `aura_ops` schema with FKs to `services`, `incidents`, and `evidence_references`; granted least-privilege access to `aura_ops_app`.
- **Automatic Incident Deduplication & Scheduler:** Implemented `AnomalyService` (cooldown-based anomaly & `AUTO_DETECTED` incident deduplication, redacted evidence attachment, audit logging) and non-overlapping `DetectionScheduler`.
- **REST APIs (`backend/app/api/routes/anomalies.py`):** Added `/api/v1/anomalies` (`GET`, `/summary`, `/service/{id}`, `/{id}`) and `/api/v1/detection` (`/status`, `/baselines`, `/models`, `POST /run`, `POST /train`).
- **Deterministic Trace Test:** Improved `test_tempo_distributed_trace_and_log_correlation` to filter traces started at or after the test's request timestamp.
- **Tests & Docs:** Added `tests/unit/test_phase5_detection_unit.py` (8 tests) and `tests/integration/test_phase5_integration.py` (1 live test); created `docs/ANOMALY_DETECTION.md`, `docs/FEATURE_ENGINEERING.md`, `docs/MODEL_EVALUATION.md`.

---

## [0.4.0] — 2026-12-24 (Phase 4 — FastAPI Backend Foundation Complete)

### Added
- **Modular FastAPI Backend (`backend/app/`):** Implemented `core/` (`config`, `security`, `redaction`, `logging`, `errors`), `database/` (`base`, `connection`), `models/` (`service`, `incident`, `evidence`, `audit`), `schemas/`, `repositories/`, `adapters/` (`http_base`, `prometheus`, `loki`, `tempo`), `normalization/`, `services/`, and `api/routes/` (`health`, `services`, `telemetry`, `evidence`, `incidents`, `audit`).
- **Isolated MySQL `aura_ops` Schema & Least-Privilege User:** Created `aura_ops` inside `cinebook-mysql` (`127.0.0.1:3307`), applied Alembic migration `0001_phase4_foundation`, and created `aura_ops_app` with zero `cinebook_*` access and `INSERT, SELECT` only on `audit_events`.
- **Security & Auditing:** Stdlib HS256 JWT (`iss`/`aud`/`exp` enforced), RBAC (`VIEWER`, `OPERATOR`, `APPROVER`, `ADMIN`, `SYSTEM_AGENT`), centralized PII/secret redaction, loopback default (`127.0.0.1:8000`), and SHA-256 hash-chained `audit_events`.
- **Automated Tests:** Added `tests/unit/test_phase4_unit.py` (8 mocked unit tests) and `tests/integration/test_phase4_integration.py` (2 live integration tests against MySQL/Prometheus/Loki/Tempo/MyCineBook); updated `tests/test_health.py` to `/health/live` & `/api/v1/services`; widened Tempo search window in `tests/observability/test_observability_e2e.py`.
- **Documentation:** Added `docs/BACKEND_ARCHITECTURE.md` and `docs/TELEMETRY_INGESTION.md`; updated `docs/PROJECT_STATUS.md`, `docs/PROJECT_CONTEXT.md`, `docs/TESTING.md`, `docs/DEPLOYMENT.md`, `README.md` (fault injection references corrected to Phase 11).

---

## [0.3.0] — 2026-12-24 (Phase 3 — Observability Integration Complete)

### Added
- **Spring Boot Instrumentation (Approved Option A, zero business-logic edits):**
  - Added `spring-boot-starter-actuator` and `micrometer-registry-prometheus` across all 7 `MyCineBook/*/pom.xml` files.
  - Permitted `/actuator/health` and `/actuator/prometheus` in `SecurityConfig.java` for `auth-service`, `catalog-service`, `booking-service`, `payment-service`, and `admin-service`.
  - Isolated Actuator to internal Docker port `9091` (`health,prometheus` only, `show-details=never`, HTTP histograms enabled, dev `mail` healthcheck disabled on `auth-service`/`notification-service`).
- **Prometheus (`prom/prometheus:v2.54.1`):** Scrapes `mycinebook-services` (`15s` interval, `3d`/`512MB` retention, `127.0.0.1:9090`), validated with `promtool check config`.
- **Grafana (`grafana/grafana:11.2.2`):** Auto-provisioned `aura-prometheus`, `aura-loki`, `aura-tempo` datasources and 8-panel dashboard `CineBook — Application Observability` (`127.0.0.1:3000`, anonymous disabled, credentials in `observability/.env`).
- **Loki (`grafana/loki:3.1.1`) & Grafana Alloy (`grafana/alloy:v1.5.1`):** Collects all `cinebook-*` container logs with `stage.replace` redaction for Bearer JWTs, `X-Internal-Api-Key`, passwords/OTPs/tokens, and emails; extracts `level` label and `trace_id`/`span_id` structured metadata (`72h` retention).
- **OpenTelemetry Java Agent (`v2.11.0`) + OTel Collector Contrib (`0.114.0`) + Grafana Tempo (`2.6.1`):** Attaches via `JAVA_TOOL_OPTIONS`, exports OTLP traces internally (`4318`) with W3C TraceContext propagation and Logback MDC `trace_id`/`span_id`, backed by Tempo (`24h` retention, `127.0.0.1:3200`).
- **Automated Observability E2E Suite:** Added `tests/observability/test_observability_e2e.py` (`10 passed` total across `tests/`).
- **Documentation:** Added `docs/OBSERVABILITY.md`, `docs/TELEMETRY_INVENTORY.md`, `docs/CHANGELOG.md`; updated `docs/ARCHITECTURE.md`, `docs/PROJECT_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/PHASE_0_TO_3_AUDIT.md`, `docs/DEPLOYMENT.md`, `docs/TESTING.md`, `README.md`.

### Removed / Replaced
- Replaced deprecated Promtail scaffold (`observability/promtail/`) and unprofiled `observability/docker-compose.yml` with staged `observability/compose.observability.yml` + Grafana Alloy.

---

## [0.2.0] — 2026-12-24 (Phase 2 — Local Environment & CineBook Startup Complete)

### Added
- Reproducible non-invasive override `docker-compose.cinebook.override.yml`, `.build/Dockerfile.runtime` (`eclipse-temurin:21-jre-alpine`), and offline Java-21 JAR build workflow.
- Stopped 7 conflicting native JDK-24 Java processes cleanly (`Option 1`) and switched `MyCineBook` cleanly to Docker (`mycinebook` Compose project).
- Enforced internal-only isolation on `cinebook-notification-service` (`8085/tcp` not published to Windows host).
- Completed `P2-11` (customer registration, dev OTP verification, login, RBAC, and admin dashboard fan-out) and `P2-12` (volume-preserving container stop/restart persistence).
- Provisioned isolated Python `3.14.3` virtual environment `backend/.venv` with pinned core dependencies.
- Documented `docs/DEPLOYMENT.md` and `docs/TESTING.md` with baseline `docker stats` (~2,007.2 MiB).

---

## [0.1.0] — 2026-12-24 (Phases 0 & 1 — Discovery & Architecture)

### Verified
- Completed read-only discovery of `MyCineBook/`: `docs/PROJECT_CONTEXT.md`, `docs/CINEBOOK_SERVICE_INVENTORY.md`, `docs/EXISTING_SYSTEM_ANALYSIS.md`.
- Completed Phase 1 specification and design suite: `docs/SRS.md`, `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/API_SPECIFICATION.md`, `docs/SECURITY_AND_SAFETY.md`, `docs/RESEARCH_NOVELTY.md`, `docs/EXPERIMENT_PLAN.md`, `docs/ADR/ADR-001`..`ADR-008` (status: `Proposed`).
- Audited Phases 0–3 in `docs/PHASE_0_TO_3_AUDIT.md`, standardized `docs/ARCHITECTURE.md` casing, and validated all 11 Mermaid diagrams in headless Chromium (`mermaid.parse()`).
