# AURA-Ops — Behavioral Invariant-Based Observability (`BEHAVIORAL_INVARIANTS.md`)

> **Phase:** 8 (Proposed Research Contribution #2)  
> **Last Updated:** 2026-12-25  
> **Package:** `backend/app/invariants/` | **Migration:** `0005_phase8_invariants` | **API:** `/api/v1/invariants`

---

## 1. Purpose

Traditional operational monitoring detects CPU, memory, latency, error-rate, and availability anomalies. **Behavioral Invariant-Based Observability** detects **functional failures and business-logic inconsistencies** even when infrastructure looks completely healthy (e.g., `HTTP 200 OK`, normal CPU/memory, service `UP`, but a confirmed booking record is missing).

---

## 2. Behavioral Monitoring Architecture

```mermaid
flowchart TB
    APP["MyCineBook Application"]
    OP["Operational Monitoring\n(Prometheus, Loki, Tempo)"]
    BH["Behavioral Monitoring\n(Read-Only API / Approved RO Views)"]
    AD["Anomaly Detection\n(Phase 5: Threshold, Z-Score, IF)"]
    IE["Invariant Rule Engine\n(Phase 8: Declarative Operators)"]
    EV["Evidence Management\n(Phase 4: evidence_references)"]
    INC["Incident Correlation\n(Deduplicated AUTO_DETECTED)"]
    RCA["Root-Cause Analysis\n(Phase 6: Symptom vs Cause)"]
    ACT["Uncertainty & Active Probes\n(Phase 7: LIKELIHOOD_UNAVAILABLE Guard)"]

    APP --> OP --> AD --> EV
    APP --> BH --> IE --> EV
    EV --> INC --> RCA --> ACT
```

---

## 3. Verified CineBook Invariants (`INV-01` – `INV-11`)

Every invariant is derived directly from verified Phase 0 source inspection (`docs/EXISTING_SYSTEM_ANALYSIS.md` §7) with **zero fabricated business rules**:

| ID | Phase 0 Alias | Name | Primary Service | Category | Severity | Availability | Baseline Defect? |
| :--- | :---: | :--- | :--- | :--- | :---: | :--- | :---: |
| `INV-01` | `INV-1` | Confirmed booking has seat lock & record integrity | `booking-service` | `STATE_CONSISTENCY` | `HIGH` | `REQUIRES_RO_DB_APPROVAL` | No |
| `INV-02` | `INV-2` | Booking group consistency & reference format | `booking-service` | `REFERENTIAL_INTEGRITY` | `HIGH` | `REQUIRES_RO_DB_APPROVAL` | No |
| `INV-03` | `INV-3` | Paid payment order matches booking & quote amount | `payment-service` | `CROSS_SERVICE_CONSISTENCY` | `CRITICAL` | `REQUIRES_RO_DB_APPROVAL` | No |
| `INV-04` | `INV-4` | Failed confirm-paid transitions to `REFUNDED` + `refund_id` | `payment-service` | `TRANSACTION_CONSISTENCY` | `CRITICAL` | `REQUIRES_RO_DB_APPROVAL` | **Yes** (`@Transactional` rollback) |
| `INV-05` | `INV-5` | Cancelled booking respects 2-hour cutoff | `booking-service` | `TEMPORAL_CONSISTENCY` | `MEDIUM` | `REQUIRES_RO_DB_APPROVAL` | No |
| `INV-06` | `INV-6` | Gateway blocks public access to `/internal/` (`404`) | `api-gateway` | `AUTHORIZATION_CONSISTENCY` | `CRITICAL` | **`LIVE_API_EXECUTABLE`** | No |
| `INV-07` | `INV-7` | Unapproved owners cannot obtain JWT tokens | `auth-service` | `AUTHORIZATION_CONSISTENCY` | `CRITICAL` | `REQUIRES_RO_DB_APPROVAL` | No |
| `INV-08` | `INV-8` | No overlapping showtimes on same screen & date | `catalog-service` | `TEMPORAL_CONSISTENCY` | `HIGH` | `PARTIAL_LIVE_API` | Ambiguous (midnight wrap) |
| `INV-09` | `INV-9` | Review uniqueness & rating bounds (`1..5`) | `booking-service` | `BUSINESS_RESPONSE_VALIDITY` | `LOW` | `PARTIAL_LIVE_API` | No |
| `INV-10` | `INV-10` | Owner settlements cannot exceed `ownerShare` | `admin-service` | `TRANSACTION_CONSISTENCY` | `HIGH` | `REQUIRES_RO_DB_APPROVAL` | **Yes** (unenforced `markPaid`) |
| `INV-11` | `INV-11` | Screen layout total seat count & valid categories | `catalog-service` | `REFERENTIAL_INTEGRITY` | `MEDIUM` | `REQUIRES_RO_DB_APPROVAL` | **Yes** (`response.get("count")` bug) |

> [!IMPORTANT]
> **`aura_ops_app` remains strictly isolated** with **zero SQL grants** on `cinebook_*` schemas. Invariants marked `REQUIRES_RO_DB_APPROVAL` honestly return `INSUFFICIENT_EVIDENCE` when evaluated live without an approved read-only database view.

---

## 4. Invariant Evaluation Workflow

```mermaid
flowchart LR
    OBS["Sanitized Observation"] --> EN{"Enabled?"}
    EN -- No --> NE["NOT_EVALUATED"]
    EN -- Yes --> TMP{"Temporal Check\n(Dup / Grace / Stale)"}
    TMP -- Dup --> NE
    TMP -- Pending/Stale --> IE["INSUFFICIENT_EVIDENCE"]
    TMP -- Ready --> PRE{"Precondition\nApplies?"}
    PRE -- No --> NE
    PRE -- Missing --> IE
    PRE -- Yes --> OP["Declarative Condition\nEvaluation (No eval/SQL)"]
    OP -- Failed --> FL["FAILED\n(BEHAVIORAL / COMBINED_ANOMALY)"]
    OP -- Missing --> IE
    OP -- All Pass --> PS["PASSED"]
```

---

## 5. Behavioral Incident Creation, RCA & Active Diagnostics

- **Anomaly Taxonomy:**
  - `BEHAVIORAL_ANOMALY`: Invariant `FAILED` while infrastructure is `NORMAL` (or `UNKNOWN`) — e.g., `HTTP 200 OK` + missing booking record.
  - `COMBINED_ANOMALY`: Invariant `FAILED` while infrastructure is `DEGRADED`.
  - `OPERATIONAL_ANOMALY`: Infrastructure `DEGRADED` without invariant violation.
- **Deduplication:** Repeated violations sharing `INV:{code}:{service}:{workflow_ref}` within `cooldown_sec` reuse the existing `Incident`, `EvidenceReference`, and `Anomaly` rows.
- **RCA Integration (`rca_integration.py`):** Maps `FAILED → SUPPORTING`, `PASSED → CONTRADICTING`, `INSUFFICIENT_EVIDENCE → MISSING`, `NOT_EVALUATED → NEUTRAL`. Always marks `is_symptom_only=True` so a violated invariant is never mistaken for the root cause itself.
- **Active Diagnostics (`diagnostics_integration.py`):** Registers 3 strictly read-only behavioral probes (`probe_gateway_internal_block`, `probe_showtime_overlap`, `probe_booking_reviews`) and honestly reports `LIKELIHOOD_UNAVAILABLE` until Phase 11/12 collects labeled multi-fault data.

---

## 6. REST API Endpoints (`/api/v1/invariants`)

- `GET /api/v1/invariants` (`VIEWER`) — list all 11 definitions (read-only)
- `GET /api/v1/invariants/summary` (`VIEWER`) — availability & status counts
- `GET /api/v1/invariants/evaluations` (`VIEWER`) — historical evaluation snapshots
- `GET /api/v1/invariants/violations` (`VIEWER`) — confirmed `FAILED` violations
- `GET /api/v1/invariants/service/{service_id}` (`VIEWER`) — per-service evaluations
- `GET /api/v1/invariants/incidents/{incident_id}` (`VIEWER`) — incident-linked evaluations
- `GET /api/v1/invariants/{invariant_id}` (`VIEWER`) — single invariant definition
- `POST /api/v1/invariants/evaluate-all` (`OPERATOR`) — evaluate all enabled invariants (read-only)
- `POST /api/v1/invariants/{invariant_id}/evaluate` (`OPERATOR`) — evaluate live or controlled fixture observation
