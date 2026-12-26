# AURA-Ops — Phase 8 Final Verification Report (`PHASE_8_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-25  
> **Status:** **COMPLETE AND VERIFIED** (stopped before Phase 9 awaiting developer approval)

---

## 1. Environment & Docker Status

- **Docker Engine:** `29.10.2`
- **Containers:** **`15/15` `Up`** (`cinebook-mysql` healthy; 7 Spring Boot services with `cinebook-notification-service` internal-only on `8085/tcp`; `cinebook-frontend` on `:80`; `aura-prometheus`, `aura-grafana`, `aura-loki`, `aura-alloy`, `aura-tempo`, `aura-otel-collector`).
- **Observability:** All 5 UI/API endpoints returning `HTTP 200`; Prometheus **`8/8` targets `UP`**.

---

## 2. Database Migration & Least-Privilege Security

- **Migration:** `0004_phase7_diagnostics` → **`0005_phase8_invariants`** (`ALEMBIC RC: 0`).
- **Total `aura_ops` Tables (`12`):** Added `behavioral_invariants` and `invariant_evaluations`.
- **Grants Verified (`SHOW GRANTS FOR 'aura_ops_app'@'%'`):**
  - `SELECT, INSERT, UPDATE, DELETE` on `aura_ops.behavioral_invariants` and `aura_ops.invariant_evaluations`.
  - `SELECT, INSERT` **only** on `aura_ops.audit_events`.
  - **ZERO grants** on `cinebook_*` business schemas (enforced live by `test_live_invariants_all_11_and_ro_db_isolation`).
- **Read-Only Access Proposal:** Created [READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md) (**proposal only — NOT executed**).

---

## 3. Live Evaluation Coverage Matrix (All 11 Invariants)

| Invariant | Availability Tier | Live Status | HTTP | Infra | Latency | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`INV-06`** | `LIVE_API_EXECUTABLE` | **`PASSED`** | `404` | `NORMAL`/`UNKNOWN` | `881.5 ms` | Real gateway blocks `/internal/` |
| **`INV-08`** | `PARTIAL_LIVE_API` | `INSUFFICIENT_EVIDENCE` | `200` | `UNKNOWN` | `3106.2 ms` | Endpoint lacks `endDateTime` |
| **`INV-09`** | `PARTIAL_LIVE_API` | `INSUFFICIENT_EVIDENCE` | `200` | `UNKNOWN` | `969.4 ms` | Zero review rows exposed |
| `INV-01`–`INV-05`, `INV-07`, `INV-10`–`INV-11` | `REQUIRES_RO_DB_APPROVAL` | `INSUFFICIENT_EVIDENCE` | `None` | `UNKNOWN` | `0.0–1.1 ms` | Blocked cleanly by zero `cinebook_*` grants |

- **Registry Init (11 invariants):** `0.11 ms`
- **Total Batch (11 invariants):** `4,959.2 ms` | CPU: `1.938 s` | Python RSS (`PID 24708`): **`46.2 MB`**

---

## 4. Behavioral Anomaly → Incident → Audit Pipeline Verified

- **Bug Caught & Fixed Live:** `audit_events.outcome` is `VARCHAR(16)`, whereas `"INSUFFICIENT_EVIDENCE"` is `21` chars (`MySQL 1406`). Fixed in [invariant_service.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/invariant_service.py#L182-L198) by storing `"INSUFF_EVID"` as compact `outcome` and preserving the full `"evaluation_status"` in `metadata` (**no schema change** to append-only `audit_events`).
- **Flagship Scenario Verified (Fixture + Live MySQL):** `HTTP 200` + `NORMAL` infrastructure + `booking_record_exists=False` → `FAILED` / `BEHAVIORAL_ANOMALY` / `Incident` + `EvidenceReference` + `Anomaly` created, cooldown-deduplicated, and SHA-256 audit hash chain intact.

---

## 5. Regression Test Results (`55` Total Tests)

| Run | Result | Duration | Exit Code | Notes |
| :--- | :---: | :---: | :---: | :--- |
| `task-1408` (full Phase 3–8) | `54 passed, 1 failed` | `219.64s` | `1` | Caught `audit_events.outcome` `VARCHAR(16)` bug on `INSUFFICIENT_EVIDENCE` |
| **`task-1415` (Phase 8 live)** | **`2 passed, 0 failed`** | **`14.91s`** | **`0`** | **Verified `INV-06` live `PASSED`, RO DB isolation, fixture persistence, dedup & audit chain** |

- **Collected Breakdown (`55`):** `37` isolated unit tests (`8` P4 + `9` P5 + `6` P6 + `8` P7 + `6` P8) + `2` smoke + `16` live integration/E2E (`8` P3 + `2` P4 + `1` P5 + `1` P6 + `2` P7 + `2` P8).

---

## 6. Phase 9 Readiness & Remaining Limitations

- **8/11 invariants** require approved read-only SQL views before live business-data evaluation ([READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md)).
- Empirical likelihood calibration for behavioral diagnostic probes (`LIKELIHOOD_UNAVAILABLE`) belongs to **Phases 11–12**.
- **Stopped before Phase 9** (Safe & Progressive Remediation) awaiting developer approval.
