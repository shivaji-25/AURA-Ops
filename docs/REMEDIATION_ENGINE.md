# AURA-Ops — Safe and Progressive Remediation (`REMEDIATION_ENGINE.md`)

> **Phase:** 9 (Proposed Research Contribution #4)  
> **Execution Mode:** **`SIMULATION_ONLY`** (zero real container restarts, zero Docker socket, zero shell commands)  
> **Package:** `backend/app/remediation/` | **Migration:** `0006_phase9_remediation` | **API:** `/api/v1/remediation`, `/api/v1/approvals`, `/api/v1/verification`

---

## 1. Remediation Architecture

```mermaid
flowchart TB
    INC["Incident + Anomalies"] --> REC["Recommendation Engine\n(9 Allowlisted Actions)"]
    RCA["RCA + Active Obs\n+ Behavioral Invariants"] --> REC
    REC --> RISK["Risk Assessment\n(LOW / MEDIUM / HIGH / CRITICAL)"]
    REC --> BR["Blast-Radius Analysis\n(NetworkX Bounded Traversal)"]
    RISK --> POL["Default-Deny Safety Policy\n(16 Gate Checks)"]
    BR --> POL
    POL -- "APPROVAL_REQUIRED" --> APR["Human Approval Workflow\n(Bound Hash + TTL + SoD)"]
    POL -- "ESCALATION_REQUIRED" --> ESC["Escalate to Operator"]
    APR -- "APPROVED" --> SIM["SIMULATION_ONLY Executor\n(Idempotent, Isolated)"]
    SIM --> VER["Simulated Verification\n(Never fakes RO-DB invariants)"]
    VER -- "VERIFIED_SUCCESS" --> DONE["Recorded (Real Incident stays OPEN)"]
    VER -- "FAILURE / PARTIAL" --> RB["Simulated Rollback / Escalation"]
```

---

## 2. Approval State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> APPROVED : APPROVER/ADMIN (SoD check)
    PENDING --> REJECTED : APPROVER/ADMIN
    PENDING --> EXPIRED : now >= expires_at
    APPROVED --> INVALIDATED : binding_hash mismatch
```

---

## 3. Safety Guarantees

- **SIMULATION_ONLY enforcement:** `RecoveryActionRegistry.register()` rejects any action whose `execution_mode != SIMULATION_ONLY`.
- **No real incident resolution:** `run_simulation()` always sets `is_real_execution=False` and `resolves_real_incident=False`.
- **No fake invariant pass:** When behavioral invariants lack approved read-only DB views, `RecoveryVerification.invariants_passed` stays `None`.
- **Bound approvals & separation of duties:** Approvals carry a SHA-256 `binding_hash` over `(recommendation_uid, target_service, action_code, rca_analysis_id, policy_version)` and block self-approval for `HIGH`/`CRITICAL` actions.
- **Audit safety:** `audit_events.outcome` is compacted to `<= 16` chars (`_compact_outcome`) while full status/decision values are stored inside `metadata`.

---

## 4. REST API Endpoints

- `GET /api/v1/remediation/actions` (`VIEWER`)
- `GET /api/v1/remediation/recommendations` (`VIEWER`)
- `GET /api/v1/remediation/recommendations/{rec_id}` (`VIEWER`)
- `POST /api/v1/remediation/recommend/{incident_id}` (`OPERATOR`)
- `GET /api/v1/approvals` (`VIEWER`)
- `POST /api/v1/approvals/{approval_id}/approve` (`APPROVER` / `ADMIN`)
- `POST /api/v1/approvals/{approval_id}/reject` (`APPROVER` / `ADMIN`)
- `POST /api/v1/remediation/simulate/{rec_id}` (`OPERATOR` — revalidates policy & binding hash)
- `GET /api/v1/remediation/executions/{execution_id}` (`VIEWER`)
- `GET /api/v1/verification/{execution_id}` (`VIEWER`)
- `GET /api/v1/remediation/history/{incident_id}` (`VIEWER`)
