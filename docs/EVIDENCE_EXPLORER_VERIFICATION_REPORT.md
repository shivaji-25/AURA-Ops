# Module 06 — Evidence Explorer Verification Report (`EVIDENCE_EXPLORER_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 06 — Evidence Explorer (`SIMULATION_ONLY` preserved; stopped before Module 07 — Active Diagnostics)

## 1. Problems Identified & Fixes
1. **Concurrent dedup race in [evidence_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/evidence_service.py):** `register_evidence()` checked duplicates before inserting without catching `IntegrityError` on `uk_evidence_incident_hash`. Added rollback + re-read dedup handling for concurrent inserts.
2. **Grafana Explore URL encoding bug:** Replaced `urlencode` on raw Python dicts (which emitted single quotes) with `quote(json.dumps(...), safe="")` for `aura-tempo` and `aura-loki` deep links (`tempo_link_valid_json=True` verified live).
3. **Missing DTO enrichment & stance literal ([schemas/evidence.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/evidence.py)):** Added optional `service_name` to `EvidenceDto` and `"NEUTRAL"` to `EvidenceStance`.
4. **Minimal frontend (`EvidencePage`):** Replaced basic 1-table view with full Sections A–G [EvidenceExplorerPage.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/EvidenceExplorerPage.jsx) and [useEvidenceData.js](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/hooks/useEvidenceData.js) (`10s` list/summary, `20s` timeline/recovery, zero automatic writes/RCA/probes).

## 2. Live MySQL State (`aura_ops`, `127.0.0.1:3307`)
- `evidence_references`: **`148`** (`147` available, `1` unavailable, `0` orphaned incidents).
  - By source type: `METRIC=67`, `PROBE=38`, `TRACE=27`, `INVARIANT=16`, `LOG=0` (live Loki queried on demand; zero fabricated rows).
  - By stance: `SUPPORTING=115`, `CONTRADICTING=33`.
  - By external system: `PROMETHEUS=102`, `TEMPO=27`, `INTERNAL=19`.
  - By data quality: `VALID=147`, `UNAVAILABLE=1`; `with_trace_id=27`.
- Related counts: `recovery_executions=15`, `recovery_verifications=15` (`SIMULATION_ONLY`), `probe_executions=38`, `invariant_evaluations=367`, `anomalies=56`.
- Verified unique constraint `uk_evidence_incident_hash (incident_id, payload_hash)`.

## 3. Live REST API Verification (`http://127.0.0.1:8000`)
| Endpoint | Auth | Status | Latency | Verified Result |
| :--- | :--- | :---: | :---: | :--- |
| `GET /api/v1/evidence/summary` | None | `401` | `151.8 ms` | Unauthenticated rejected |
| `GET /api/v1/evidence/summary` | `VIEWER` | `200` | `113.4 ms` | Exact parity: `total=148`, `avail=147`, `unavail=1`, `metric=67`, `log=0`, `trace=27`, `inv=16`, `probe=38`, `sup=115`, `con=33` |
| `GET /api/v1/evidence?limit=5` | `VIEWER` | `200` | `42.7 ms` | `total=148`, `service_name=booking-service` on ID `148` |
| `GET /api/v1/evidence/148/details` | `VIEWER` | `200` | `63.7 ms` | `availability_state=AVAILABLE`, `dashboard_url`, `loki_logs_url` |
| `GET /api/v1/evidence/9999999/details` | `VIEWER` | `404` | `38.8 ms` | Missing ID returns `404` |
| `GET /api/v1/evidence/timeline?limit=30` | `VIEWER` | `200` | `192.0 ms` | `count=30` across modalities ordered by `observed_at` |
| `GET /api/v1/evidence/recovery-verification?limit=10` | `VIEWER` | `200` | `33.4 ms` | `mode=SIMULATION_ONLY`, `count=10` |
| `GET /api/v1/evidence/correlate/trace/bad-trace!` | `VIEWER` | `400` | `53.3 ms` | Rejects malformed trace ID |
| `GET /api/v1/evidence/correlate/trace/58f031e9263d5c3e1cfa18b96b0ce70d` | `VIEWER` | `200` | `2,202.9 ms` | `db_ev=1`, `tempo=True`, `loki=True`, `tempo_link_valid_json=True` |
| `GET /api/v1/evidence/export?source_type=METRIC` | `VIEWER` | `200` | `88.2 ms` | `text/csv`, `68` lines (header + `67` metric rows, formula-safe) |
| `POST /api/v1/evidence` | `VIEWER` | `403` | `36.7 ms` | RBAC blocks `VIEWER` writes |

## 4. Automated Test & Build Results
- **Python Full Run (`task-676`, single run):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/ tests/test_health.py experiments/tests research/tests -v` → **`106 passed, 1 failed, 1 warning` in `191.40s` (`RC=1`)**.
  - `test_module06_evidence_explorer.py` **PASSED** inside full run.
  - Sole failure was transient `test_live_telemetry_overview_and_mysql_parity` (`api-gateway.cpu_pct is None` during instant scrape).
- **Separate Diagnostic Re-check (`task-687`):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/test_module01_system_overview.py -v` → **`2 passed, 1 warning` in `9.88s`** (confirms transient Prometheus scrape gap; reported separately, not combined with `task-676`).
- **Frontend Vitest (`task-675`):** **`15 passed (15)`** (`20.76s`, `TEST_EXIT=0`). Includes `EvidenceExplorerPage` KPIs, tabs, details drawer, `SIMULATION_ONLY` recovery notice, and trace correlation callback.
- **Production Build (`task-675`):** `vite build` → **`2,886` modules transformed** (`35.44s`, `BUILD_EXIT=0`).
- **Security Hygiene:** `SECURITY_HYGIENE_OK` (`424` tracked files, `0` secret matches, `.env.example` clean).

## 5. Honest Status Table
| Component | Status | Notes |
| :--- | :---: | :--- |
| Evidence Backend APIs, Dedup & Correlation | `VERIFIED_COMPLETE` | `/summary`, `/timeline`, `/recovery-verification`, `/correlate/trace/{id}`, `/export`, `/{id}/details`, `IntegrityError` dedup |
| Evidence Explorer Frontend (`EvidenceExplorerPage`) | `VERIFIED_COMPLETE` | KPIs, filters, source tabs, details drawer, trace correlation, timeline, analytics charts |
| Grafana / Loki / Tempo Deep Links | `VERIFIED_COMPLETE` | JSON-encoded `left` query params (`tempo_link_valid_json=True`) |
| Recovery Verification Evidence | `SIMULATION_ONLY` | Explicitly labeled; never proves real container recovery |
| Live Persisted `LOG` Rows in `evidence_references` | `NOT_IMPLEMENTED` (0 rows) | Loki logs queried live on demand via trace correlation & incident telemetry; zero fabricated rows |
| Live Browser Screenshots | `NOT_TESTED` | Chrome `DevToolsActivePort` unavailable on host |
| `cinebook-{booking,notification,payment}-service` | `BLOCKED` | Externally exited (`143`); untouched |
| Pre-existing `audit_events` Fork (`547`/`548`) & Migration `0008` | `BLOCKED` | Append-only table & no DDL grants for `aura_ops_app` |
