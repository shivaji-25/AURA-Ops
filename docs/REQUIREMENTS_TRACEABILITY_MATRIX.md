# AURA-Ops — Requirements Traceability Matrix (`REQUIREMENTS_TRACEABILITY_MATRIX.md`)

> **Date:** 2026-12-26 (updated post-Phase 12F verification) | **Total Inspected:** `61` requirements  
> **Status Counts:** `VERIFIED_COMPLETE=43` (`70.49%`) | `PARTIALLY_IMPLEMENTED=10` | `NOT_IMPLEMENTED=3` | `SIMULATION_ONLY=2` | `FIXTURE_ONLY=2` | `BLOCKED=1`

| ID | Phase | Requirement | Status | Evidence (File / Runtime) | Remaining Gap | Priority |
| :--- | :-: | :--- | :---: | :--- | :--- | :-: |
| P0-01 | 0 | Service inventory & dependencies | `VERIFIED_COMPLETE` | `docs/CINEBOOK_SERVICE_INVENTORY.md` | None | Low |
| P0-02 | 0 | Existing defects & `INV-1..11` discovery | `VERIFIED_COMPLETE` | `docs/EXISTING_SYSTEM_ANALYSIS.md` | None | Low |
| P0-03 | 0 | Read-only preservation of `MyCineBook/` | `VERIFIED_COMPLETE` | Only Phase 3 Option A Actuator edits | None | Low |
| P1-01 | 1 | SRS & functional/NFR specification | `VERIFIED_COMPLETE` | `docs/SRS.md` | None | Low |
| P1-02 | 1 | Architecture & Mermaid diagrams | `VERIFIED_COMPLETE` | `docs/ARCHITECTURE.md` | Refresh Phase 8–10 diagrams | Low |
| P1-03 | 1 | Data model & API spec | `VERIFIED_COMPLETE` | `docs/DATA_MODEL.md`, `docs/API_SPECIFICATION.md` | Sync `0005`/`0006` columns | Low |
| P1-04 | 1 | Formal acceptance of `ADR-001`–`ADR-008` | `PARTIALLY_IMPLEMENTED` | All 8 ADRs still `Proposed`; `ADR-008` cites `8 GB` | Developer sign-off required | Medium |
| P2-01 | 2 | Dockerized `MyCineBook` (`9/9` Up) | `VERIFIED_COMPLETE` | `docker ps` (`9/9` Up, `mysql` healthy) | None | Low |
| P2-02 | 2 | Internal-only `notification-service:8085` | `VERIFIED_COMPLETE` | `docker ps`: `8085/tcp` unpublished | None | Low |
| P2-03 | 2 | Isolated Python `.venv` (`3.14.3`) | `VERIFIED_COMPLETE` | `backend/.venv` | Pin exact lock versions | Low |
| P3-01 | 3 | Spring Boot Actuator/Micrometer (`7/7`) | `VERIFIED_COMPLETE` | `8/8` Prometheus targets `UP` | None | Low |
| P3-02 | 3 | Grafana provisioning & dashboard | `VERIFIED_COMPLETE` | `observability/grafana/` | None | Low |
| P3-03 | 3 | Loki + Grafana Alloy redaction | `VERIFIED_COMPLETE` | All `9` service labels in Loki | None | Low |
| P3-04 | 3 | OTel Agent + Collector + Tempo tracing | `VERIFIED_COMPLETE` | `7/7` services in Tempo | None | Low |
| P3-05 | 3 | `frontend` Nginx dedicated metrics | `PARTIALLY_IMPLEMENTED` | Logs only in Loki; no exporter | Add optional Nginx exporter | Medium |
| P3-06 | 3 | `mysql-db` dedicated metrics exporter | `PARTIALLY_IMPLEMENTED` | Logs only in Loki; no exporter | Add optional `mysqld_exporter` | Medium |
| P4-01 | 4 | Modular FastAPI backend & lifespan | `VERIFIED_COMPLETE` | `backend/app/main.py` (`66` ops) | None | Low |
| P4-02 | 4 | Isolated `aura_ops` schema & `aura_ops_app` | `VERIFIED_COMPLETE` | `18` tables (Alembic `0001–0007`), `0` `cinebook_*` grants | None | Low |
| P4-03 | 4 | Telemetry adapters (`Prom`, `Loki`, `Tempo`) | `VERIFIED_COMPLETE` | `backend/app/adapters/` | None | Low |
| P4-04 | 4 | Data normalization (missing != zero) | `VERIFIED_COMPLETE` | `backend/app/normalization/` | None | Low |
| P4-05 | 4 | Service registry (`9` components) | `VERIFIED_COMPLETE` | `aura_ops.services` (`9` rows) | None | Low |
| P4-06 | 4 | Incidents & compact Evidence persistence | `VERIFIED_COMPLETE` | `incidents=25`, `evidence=57` | None | Low |
| P4-07 | 4 | HS256 JWT validation & RBAC | `VERIFIED_COMPLETE` | `64/66` ops protected, `HTTPBearer` | None | Low |
| P4-08 | 4 | SHA-256 hash-chained `audit_events` | `VERIFIED_COMPLETE` | `146` rows, `valid=True`, `broken=None` | Widen `outcome` from `varchar(16)` | Low |
| P4-09 | 4 | Interactive login, user store & logout | `VERIFIED_COMPLETE` | `routes/auth.py`, `routes/users.py`, `0007`, Argon2id, `test_phase12b_auth_security_unit.py` | None | Low |
| P4-10 | 4 | API rate limiting on FastAPI | `VERIFIED_COMPLETE` | `core/rate_limit.py` (`HTTP 429` on login/diag/sim) | Optional per-user distributed store | Low |
| P5-01 | 5 | Feature extraction & data quality | `VERIFIED_COMPLETE` | `backend/app/detection/feature_extractor.py` | None | Low |
| P5-02 | 5 | Static threshold & stabilized Z-score `v1.1` | `VERIFIED_COMPLETE` | `threshold_detector.py`, `zscore_detector.py` | None | Low |
| P5-03 | 5 | Isolation Forest training (`READY`/`NOT_READY`) | `VERIFIED_COMPLETE` | `isolation_forest.py` | None | Low |
| P5-04 | 5 | Isolation Forest held-out empirical eval | `PARTIALLY_IMPLEMENTED` | Marked `TRAINED`, not `EVALUATED` | Held-out labeled real dataset | **High** |
| P5-05 | 5 | Anomaly dedup, auto-incidents & scheduler | `VERIFIED_COMPLETE` | `detection_scheduler.py`, `anomalies=15` | None | Low |
| P6-01 | 6 | Directed NetworkX dependency graph | `VERIFIED_COMPLETE` | `9` nodes, `18` edges, cycle-safe | None | Low |
| P6-02 | 6 | Temporal correlation (`ONLINE` no-leakage) | `VERIFIED_COMPLETE` | `temporal_correlation.py` | None | Low |
| P6-03 | 6 | Metric, Log, Trace analyzers | `VERIFIED_COMPLETE` | `backend/app/rca/` | None | Low |
| P6-04 | 6 | Versioned RCA & `FOR UPDATE` concurrency | `VERIFIED_COMPLETE` | `rca_analyses=27`, `candidates=774` | None | Low |
| P6-05 | 6 | Ground-truth live RCA validation | `PARTIALLY_IMPLEMENTED` | Only synthetic/fixture ground truth | Live labeled faults | **High** |
| P7-01 | 7 | Belief estimator & Shannon entropy | `VERIFIED_COMPLETE` | `belief_estimator.py`, `entropy.py` | None | Low |
| P7-02 | 7 | Read-only probe registry (`6` probes) | `VERIFIED_COMPLETE` | `probe_registry.py`, `probe_executions=12` | None | Low |
| P7-03 | 7 | EIG, cost model `cost-v1.0`, Bayesian update | `VERIFIED_COMPLETE` | `DIAG-8569EA6B0426` verified to 6 dp | Align ordinal vs measured cost scale | Medium |
| P7-04 | 7 | Empirical likelihood calibration | `PARTIALLY_IMPLEMENTED` | `EXPERT_PRIOR` only (not calibrated) | Calibrate with real fault runs | **High** |
| P8-01 | 8 | Declarative invariant engine (`INV-01..11`) | `VERIFIED_COMPLETE` | `backend/app/invariants/`, `0005` | None | Low |
| P8-02 | 8 | Live `INV-06` gateway internal block | `VERIFIED_COMPLETE` | `3/3` `PASSED` (`HTTP 404`) | None | Low |
| P8-03 | 8 | Live `INV-08` & `INV-09` partial API checks | `PARTIALLY_IMPLEMENTED` | `6/6` `INSUFFICIENT_EVIDENCE` | Missing `endDateTime` / review rows | Medium |
| P8-04 | 8 | Live `INV-01..05, 07, 10, 11` DB evidence | `BLOCKED` | `ro_evidence_views_proposal.sql` schema-validated (`TOTAL_MISSING_REFS=0`; `aura_ops_ro`/`views=0`) | Needs approved RO DB views (`INV-05` also lacks `cancelled_at`) | **Critical** |
| P8-05 | 8 | Wire `rca_integration` & `diagnostics_integration` | `VERIFIED_COMPLETE` | `incident_analyzer.py`, `evidence_evaluator.py`, `ranking_engine.py`, `diagnostics_service.py`, `test_phase12c_*` | None (`LIKELIHOOD_UNAVAILABLE` honestly preserved) | Low |
| P8-06 | 8 | Periodic `InvariantScheduler` | `VERIFIED_COMPLETE` | `invariant_scheduler.py`, `main.py`, `GET /api/v1/invariants/scheduler/status` | None (opt-in disabled by default) | Low |
| P9-01 | 9 | `SIMULATION_ONLY` action registry (`9` actions) | `VERIFIED_COMPLETE` | `action_registry.py` | None | Low |
| P9-02 | 9 | Risk, blast-radius & 16-gate policy | `VERIFIED_COMPLETE` | `risk_assessment.py`, `blast_radius.py`, `safety_policy.py` | Expose `POST /evaluate-policy` route | Low |
| P9-03 | 9 | Bound approvals, TTL, SoD & audit | `VERIFIED_COMPLETE` | `recovery_approvals=3`, `verifications=2` | None | Low |
| P9-04 | 9 | Actual infrastructure recovery & real MTTR | `SIMULATION_ONLY` | `is_real_execution=False` enforced | Deferred (requires separate approval) | Medium |
| P10-01 | 10 | 12-view React dashboard & Vite build | `VERIFIED_COMPLETE` | `frontend/src/`, `vite build` `2,874` modules (`18.85s`) | None | Low |
| P10-02 | 10 | Dashboard API route parity & graph UX | `PARTIALLY_IMPLEMENTED` | Fixed `/health`, `/audit/verify-chain`, `.intact`, `LoginPage`, `UsersPage` | React Flow graph & global filters | Medium |
| P10-03 | 10 | Frontend tests, lint & TypeScript | `PARTIALLY_IMPLEMENTED` | Vitest `4/4` (`31.42s`) + RTL + `vite build` green | Add ESLint & Playwright E2E | Medium |
| P11-01 | 11 | Typed `experiments/` runner (`F01–F12`) | `VERIFIED_COMPLETE` | Zero-leakage modular runner, `extra="forbid"`, real `RcaEngine` (`v1.0`/`v1.1`), label-flip test & `84/84` pytest (`P12D-D6A7A639`) | None (replay/dev verified) | Low |
| P11-02 | 11 | `F01` isolated normal workload control | `PARTIALLY_IMPLEMENTED` | `8` warm-up + `24` steady GETs (`0` false alerts, `INV-06=PASSED`, `LIVE_DEVELOPMENT`) | Re-run on isolated `aura-exp` clone | Medium |
| P11-03 | 11 | Live isolated faults (`F02–F12`) | `FIXTURE_ONLY` | Synthetic/simulated (`0.09–0.43 GB` free RAM) | Dedicated low-RAM/cloud testbed | **Critical** |
| P12-01 | 12 | `N=30` paired benchmark + stats + SVGs | `FIXTURE_ONLY` | Non-circular `calib=60`/`test=40` + Holm-Bonferroni + `15` SVGs (`phase12e_full_evaluation.json`) | Live isolated fault corpus pending | **High** |
| P12-02 | 12 | Full `B1–B5` baselines & `A2–A7` ablations | `VERIFIED_COMPLETE` | `research/baselines/`, `research/ablations/`, CSVs, SVGs, `89/89` pytest | None (replay/fixture scope) | Low |
| P12-03 | 12 | Phase 12 formal docs suite | `VERIFIED_COMPLETE` | `RESEARCH_*`, `BASELINE_COMPARISON`, `ABLATION_STUDY`, `STATISTICAL_ANALYSIS`, `PHASE_12E_VERIFICATION_REPORT` | None | Low |
| OPS-01 | Ops | Git repo init & CI/CD GitHub Actions | `PARTIALLY_IMPLEMENTED` | `origin/main` `bc5a4e9` + `4` CI workflows locally validated (`YAML_RC=0`, `HYGIENE_RC=0`) | Hosted GitHub runs pending push approval | Medium |
| OPS-02 | Ops | Backup/restore drill & Docker `127.0.0.1` bind | `SIMULATION_ONLY` | `docker-compose.loopback.override.yml` (`RC=0`), `BACKUP_AND_RESTORE.md` & live 18-table snapshot | Approval for loopback bind, password rotation & disposable restore drill | **High** |
