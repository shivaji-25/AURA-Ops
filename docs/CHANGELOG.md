# AURA-Ops — Changelog (`CHANGELOG.md`)

All notable engineering milestones across Phases 0–12C are recorded here.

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
