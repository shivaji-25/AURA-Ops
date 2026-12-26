# Module 05 — Root-Cause Analysis Verification Report (`RCA_INTEGRATION_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 05 — Root-Cause Analysis (`SIMULATION_ONLY` preserved; stopped before Module 06 — Evidence Explorer)

## 1. Problems Identified & Bugs Fixed
1. **Operator-precedence bug in [evidence_evaluator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/evidence_evaluator.py#L94):** `(cand.cause_category == "DB_POOL_EXHAUSTION" and "hikari" in mk or "db_pool" in mk)` matched *any* candidate category whenever an anomaly contained `"db_pool"`. Fixed with explicit parentheses and verified by `test_evidence_evaluator_db_pool_precedence_fix`.
2. **Parallel span inflation in [trace_analyzer.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/trace_analyzer.py) & [tempo.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/adapters/tempo.py):** Added `start_ms`/`end_ms` to `SpanSummary` and switched child-wait aggregation to use `merge_intervals()` (with sum fallback when timestamps are absent) so concurrent fan-out calls do not inflate downstream wait time. Verified by `test_trace_analyzer_merges_parallel_child_spans`.
3. **Frontend/backend DTO mismatch in [schemas/rca.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/rca.py):** Legacy `RcaPage` read `c.service_name` and `c.hop_distance`, neither of which existed on `RootCauseCandidateDto`. Enriched DTO with optional `service_name`, `hop_distance`, `is_dependency_only`, and `belief_provenance` (`HEURISTIC_SCORE` vs `EMPIRICALLY_CALIBRATED`).
4. **Minimal RCA UI:** Replaced the basic 2-card `RcaPage` with full Sections A–I [RcaDashboardPage.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/RcaDashboardPage.jsx) and race-safe [useRcaData.js](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/hooks/useRcaData.js) (`AbortController` + monotonic sequence token, `10s` read-only polling, never auto-triggers `POST /rca/analyze`).

## 2. Live MySQL State (`aura_ops`, `127.0.0.1:3307`)
- `rca_analyses`: **`95`** (`COMPLETED=90`, `INSUFFICIENT_EVIDENCE=5`; `ranker-v1.0=41`, `ranker-v1.1=54`; `24` distinct incidents analyzed).
- `root_cause_candidates`: **`3,587`** (`3,286` tied, `0` non-null `probability`, `438` dependency-only `raw_score=0.5000` — honestly flagged `is_dependency_only=True`).
- `diagnostic_sessions`: **`19`** (`HEURISTIC` provenance); `probe_executions`: **`38`**.
- `invariant_evaluations`: **`367`** (`FAILED=34`, `PASSED=30`, `INSUFFICIENT_EVIDENCE=303`).
- `evidence_references`: **`148`** (`147` available); `remediation_actions`: **`16`**.
- `audit_events`: **`732`** (`RCA_ANALYZED=95`, `DIAGNOSTIC_SESSION_COMPLETED=19`).

## 3. Live REST API Verification (`http://127.0.0.1:8000`)
| Endpoint | Auth | Status | Latency | Verified Result |
| :--- | :--- | :---: | :---: | :--- |
| `GET /api/v1/rca/summary` | None | `401` | `117.6 ms` | Unauthenticated rejected |
| `GET /api/v1/rca/summary` | `VIEWER` | `200` | `53.2 ms` | `total_analyses=95`, `incidents_analyzed=24`, `completed_analyses=90`, `inconclusive_analyses=5`, `avg_duration_ms=3584.76`, `available_evidence_count=147` |
| `GET /api/v1/rca/incidents?limit=5` | `VIEWER` | `200` | `52.9 ms` | `total=66`, `5` rows enriched with anomaly/evidence counts & latest RCA status |
| `GET /api/v1/rca/incidents/65/context` | `VIEWER` | `200` | `170.2 ms` | `diagnosis_status=CORRELATED_LEAD`, `59` candidates (`#1 SLOW_DATABASE:booking-service`, `score=1.4000`, `hop=1`, `HEURISTIC_SCORE`), `4` history runs, `ev_counts={'SUPPORTING':3,'CONTRADICTING':2}`, `DIAG-079F3CFC3AE7` (`H=5.7721→5.2215`, `dH=0.5507`, `2` probes), `9n/18e` graph, Grafana deep link |
| `GET /api/v1/rca/compare` | `VIEWER` | `200` | `44.4 ms` | `44` candidate diffs across iterations |
| `GET /api/v1/rca/incidents/9999999/context` | `VIEWER` | `404` | `38.1 ms` | Nonexistent incident returns `404` |
| `POST /api/v1/rca/analyze/65` | `VIEWER` | `403` | `27.7 ms` | RBAC blocks `VIEWER` from running RCA |
| `GET /api/v1/rca/analyses/RCA-7612A1333CD0/export?format=json` | `VIEWER` | `200` | `37.6 ms` | `application/json`, `111,448` bytes |
| `GET /api/v1/rca/analyses/RCA-7612A1333CD0/export?format=csv` | `VIEWER` | `200` | `49.4 ms` | `text/csv`, `60` lines (header + `59` candidates, formula-safe) |

## 4. Automated Test & Build Results
- **Python (`task-621`, single run):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/ tests/test_health.py experiments/tests research/tests -v` → **`106 passed, 0 failed, 1 warning` in `158.69s` (`RC=0`)**. Includes `tests/unit/test_module05_rca_dashboard.py` (`3/3`).
- **Frontend Vitest (`task-620`):** **`14 passed (14)`** (`10.40s`, `TEST_EXIT=0`). Includes `RcaDashboardPage` KPIs, `N/A (HEURISTIC_SCORE)`, entropy bits, RBAC gating, diagnostics navigation, and export callback.
- **Production Build (`task-620`):** `vite build` → **`2,884` modules transformed** (`10.00s`, `BUILD_EXIT=0`).
- **Security Hygiene:** `SECURITY_HYGIENE_OK` (`424` tracked files, `0` secret matches, `.env.example` clean).

## 5. Research Validity & Honest Status Table
| Component | Status | Notes |
| :--- | :---: | :--- |
| RCA Backend Engine, Bug Fixes & APIs | `VERIFIED_COMPLETE` | Fixed `db_pool` precedence & parallel span merge; added `/summary`, `/incidents`, `/compare`, `/{id}/context`, `/export` |
| RCA Frontend Dashboard (`RcaDashboardPage`) | `VERIFIED_COMPLETE` | Sections A–I, race-safe `useRcaData`, `9n/18e` SVG graph, entropy panel, history comparison, RBAC |
| Dependency Graph (`graph-v1.0`) | `VERIFIED_COMPLETE` | `9` nodes / `18` edges; cycle-safe bounded BFS (`catalog-service` ↔ `booking-service`) |
| Uncertainty & Active Diagnostics Integration | `VERIFIED_COMPLETE` | Exact Shannon entropy in bits (`HEURISTIC` provenance distinct from calibrated probability) |
| Behavioral Invariant Integration | `VERIFIED_COMPLETE` | Symptom-only (`is_symptom_only=True`); `INSUFFICIENT_EVIDENCE` preserved honestly |
| Remediation Recommendations | `SIMULATION_ONLY` | Preserved; no real container restarts |
| Live Browser Screenshots | `NOT_TESTED` | Chrome `DevToolsActivePort` unavailable on host |
| `cinebook-{booking,notification,payment}-service` | `BLOCKED` | Externally exited (`143`); left untouched |
| Pre-existing `audit_events` Fork (`547`/`548`) & Migration `0008` | `BLOCKED` | Append-only table & no DDL grants for `aura_ops_app` |

## 6. Manual Demonstration Procedure
1. Open `http://localhost:5173` and sign in as an `OPERATOR` or `ADMIN`.
2. Navigate to **Root-Cause Analysis** in the sidebar.
3. Select Incident `#65` (`api-gateway`) to inspect the `59` ranked candidates, `9n/18e` dependency graph, `SUPPORTING`/`CONTRADICTING` evidence tabs, Shannon entropy reduction (`5.7721 → 5.2215 bits`), analysis history, and side-by-side comparison.
4. Click **Export JSON** / **Export CSV** or navigate to **Evidence Explorer** / **Active Diagnostics** / **Grafana**.
5. Click **Run Analysis** (only `OPERATOR+`) to execute a fresh concurrency-safe RCA iteration persisted to MySQL.
