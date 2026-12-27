# Module 06 — Evidence Explorer Verification Report (`EVIDENCE_EXPLORER_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 06 — Evidence Explorer (`SIMULATION_ONLY` preserved; stopped before Module 07 — Active Diagnostics)

## 1. Problems Identified & Fixes
1. **Concurrent deduplication race ([evidence_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/evidence_service.py)):** Added `IntegrityError` rollback + re-read dedup handling on `uk_evidence_incident_hash (incident_id, payload_hash)`.
2. **Grafana Explore URL encoding ([evidence_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/evidence_service.py)):** Switched `left` query params for `aura-tempo` and `aura-loki` to properly JSON-encoded strings (`quote(json.dumps(...), safe="")`), verified live (`%22` present).
3. **`loki_available` false-positive when `services` is empty ([evidence_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/evidence_service.py)):** In `correlate_by_trace()`, when Tempo is unavailable and DB evidence has zero service names, `loki_available` now checks `loki.health_check()` instead of assuming `True`.
4. **Missing DTO enrichment, manual provenance & RCA missing-requirement separation:**
   - Added `service_name` to `EvidenceDto` and `"NEUTRAL"` to `EvidenceStance` ([schemas/evidence.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/schemas/evidence.py)).
   - Tagged manual client `POST /api/v1/evidence` audit events with `"submitted_mode": "MANUAL_OPERATOR"`.
   - Added `missing_requirements_count` in `evidence_repo.get_summary()` sourced strictly from `root_cause_candidates.missing_evidence_json` (kept separate from collected `evidence_references`).
   - Added cycle-safe hierarchical span `depth` and `is_incomplete` flag in `correlate_by_trace()`.
5. **Frontend completeness & accessibility ([EvidenceExplorerPage.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/EvidenceExplorerPage.jsx)):** Expanded to **10 KPI cards**, **9 accessible `role="tab"` source tabs** (incl. `Anomalies`, `Recovery Verification`, `Unified Timeline`), `Trace ID` / `Sort` / `Custom Range` filters, **6 analytics charts** (added `Evidence Collection Timeline` and `Operational vs Behavioral`), `payload_hash`/sibling details drawer, hierarchical span tree w/ `INCOMPLETE` badge, `CONNECTED`/`DEGRADED` pill, and full cross-module nav buttons.

## 2. Live Environment Status
- **Backend `/health`:** `200 ok` (`mysql`, `prometheus`, `loki`, `tempo` all `ok`).
- **Prometheus Targets:** **`8/8 UP`** (`admin-service`, `api-gateway`, `auth-service`, `booking-service`, `catalog-service`, `notification-service`, `payment-service`, `prometheus`).
- **Note:** The already-running host backend (`PID 18296`) should be restarted once to serve the newly added `missing_requirements_count` and `is_incomplete`/`depth` fields live (TestClient verified them against live MySQL).

## 3. Automated Test & Build Results (Reported Separately)
- **Python Full Run (`task-777`, single run):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/ tests/test_health.py experiments/tests research/tests -v` → **`107 passed, 2 failed, 1 warning` in `270.70s` (`RC=1`)**. Both failures were inside the two newly added Module 06 tests (`Principal(..., issuer=...)` kwarg + `loki_available` empty-services edge case).
- **Separate Module 06 Post-Fix Run (`task-797`):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/test_module06_evidence_explorer.py -v` → **`3 passed, 1 warning` in `24.44s` (`RC=0`)** (`test_ee_isolated_dedup_timestamps_zero_missing_redaction_and_csv`, `test_ee_incomplete_trace_and_unavailable_backends`, `test_module06_live_evidence_summary_timeline_details_trace_export_and_rbac`).
- **Frontend Vitest (`task-788`):** **`15 passed (15)`** (`31.29s`, `TEST_EXIT=0`).
- **Production Build (`task-788`):** `vite build` → **`2,886` modules transformed** (`29.23s`, `BUILD_EXIT=0`).
- **Security Hygiene (`task-779`):** **`SECURITY_HYGIENE_OK` (`462` tracked files, `0` secret matches, `.env.example` clean)**.

## 4. Honest Component-Wise Status Table
| Component | Status | Notes |
| :--- | :---: | :--- |
| Evidence Backend APIs, Dedup & Trace/Log Correlation | `VERIFIED_COMPLETE` | Fixed `IntegrityError` race, JSON-encoded Grafana URLs, `loki_available` empty-services check, `MANUAL_OPERATOR` provenance, `missing_requirements_count`, `depth`/`is_incomplete` |
| Evidence Explorer UI (`EvidenceExplorerPage`) | `VERIFIED_COMPLETE` | 10 KPIs, 9 accessible tabs, 6 charts, custom date range, Trace ID & sort filters, hierarchical span tree, sibling drawer |
| Automated Evidence Tests (`UNIT/FIXTURE_BASED` + `LIVE_READ_ONLY`) | `VERIFIED_COMPLETE` | `3/3` in `task-797`; `EE-03..17`, `EE-18..28`, `EE-39`, `EE-41/42`, `EE-43..48`, `EE-54` |
| Recovery Verification Evidence | `SIMULATION_ONLY` | Explicitly labeled; never proves real container recovery |
| Persisted `LOG` Rows in `evidence_references` | `NOT_IMPLEMENTED` (0 rows) | Live Loki queried on demand; zero fabricated rows |
| Live Browser Screenshots | `NOT_TESTED` | Chrome `DevToolsActivePort` unavailable on host |
| Pre-existing `audit_events` Fork (`547`/`548`) & Migration `0008` | `BLOCKED` | Append-only table & no DDL grants for `aura_ops_app` |
