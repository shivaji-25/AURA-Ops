# AURA-Ops — Database Design (`DATA_MODEL.md`)

> **Target Engine:** MySQL `8.0` (schema name: `aura_ops`, logically separated from all 5 `MyCineBook` databases; InnoDB, `utf8mb4_unicode_ci`)  
> **Status:** Phase 1 — Proposed Schema Design  
> **Strict Notice:** **No SQL commands, DDL scripts, or migrations have been executed in Phase 1.** Raw time-series metrics, full log bodies, and trace spans are **never** stored in MySQL — only structured metadata and external references (PromQL, LogQL, Tempo trace IDs, hashes).

---

## 1. Complete Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    services ||--o{ anomalies : "exhibits"
    services ||--o{ incidents : "primary_target"
    services ||--o{ root_cause_candidates : "implicated_in"
    services ||--o{ diagnostic_probes : "target_of"
    services ||--o{ behavioral_invariants : "scoped_to"

    incidents ||--o{ anomalies : "correlates"
    incidents ||--o{ evidence_references : "collects"
    incidents ||--o{ root_cause_candidates : "evaluates"
    incidents ||--o{ probe_executions : "triggers"
    incidents ||--o{ invariant_evaluations : "checks"
    incidents ||--o{ remediation_actions : "proposes"
    incidents ||--o{ audit_events : "records"

    root_cause_candidates ||--o{ evidence_references : "linked_evidence"
    diagnostic_probes ||--o{ probe_executions : "executed_as"
    probe_executions ||--o| evidence_references : "produces"

    behavioral_invariants ||--o{ invariant_evaluations : "evaluated_as"
    invariant_evaluations ||--o| evidence_references : "produces"

    remediation_actions ||--o{ recovery_approvals : "gated_by"
    remediation_actions ||--o{ recovery_executions : "executed_as"
    recovery_executions ||--o{ recovery_verifications : "verified_by"
    recovery_executions ||--o| recovery_executions : "rollback_of"

    services {
        bigint service_id PK
        varchar name UK
        varchar service_type
        int port
        varchar gateway_route
        boolean is_internal_only
        varchar criticality_tier
        json dependency_names
        varchar health_status
        datetime last_seen_at
        datetime created_at
    }

    incidents {
        bigint incident_id PK
        varchar incident_key UK
        varchar title
        varchar severity
        varchar status
        bigint primary_service_id FK
        varchar correlation_window_key
        decimal current_entropy
        decimal top_confidence
        boolean is_baseline_known
        varchar run_id
        datetime started_at
        datetime resolved_at
        datetime created_at
        datetime updated_at
    }

    anomalies {
        bigint anomaly_id PK
        bigint service_id FK
        bigint incident_id FK
        varchar signal_type
        varchar metric_or_event_key
        varchar detector_name
        decimal observed_value
        decimal baseline_value
        decimal anomaly_score
        varchar severity
        varchar external_ref
        datetime detected_at
        datetime created_at
    }

    evidence_references {
        bigint evidence_id PK
        bigint incident_id FK
        bigint candidate_id FK
        varchar source_type
        varchar stance
        varchar external_system
        varchar external_ref
        varchar payload_hash
        text summary_redacted
        decimal weight_contribution
        boolean is_available
        datetime observed_at
        datetime created_at
    }

    root_cause_candidates {
        bigint candidate_id PK
        bigint incident_id FK
        bigint service_id FK
        varchar cause_code
        varchar description
        int rank_position
        decimal raw_score
        decimal probability
        varchar causal_status
        json score_breakdown
        int iteration_no
        datetime created_at
    }

    diagnostic_probes {
        bigint probe_id PK
        varchar probe_code UK
        varchar name
        bigint target_service_id FK
        varchar probe_type
        boolean is_read_only
        json parameter_schema
        json outcome_likelihoods
        decimal cost_weight
        int timeout_ms
        int cooldown_sec
        boolean is_enabled
        datetime created_at
    }

    probe_executions {
        bigint execution_id PK
        bigint incident_id FK
        bigint probe_id FK
        bigint evidence_id FK
        varchar idempotency_key UK
        varchar selection_policy
        decimal utility_score
        decimal entropy_before
        decimal entropy_after
        varchar outcome_label
        int duration_ms
        varchar status
        varchar triggered_by
        datetime executed_at
    }

    behavioral_invariants {
        bigint invariant_id PK
        varchar invariant_code UK
        varchar name
        bigint target_service_id FK
        varchar adapter_type
        text check_spec_json
        varchar severity
        boolean is_baseline_known
        int timeout_ms
        int schedule_sec
        boolean is_enabled
        int version
        datetime created_at
    }

    invariant_evaluations {
        bigint evaluation_id PK
        bigint invariant_id FK
        bigint incident_id FK
        bigint evidence_id FK
        varchar status
        int violation_count
        json redacted_sample_refs
        int duration_ms
        varchar trigger_source
        datetime evaluated_at
    }

    remediation_actions {
        bigint action_id PK
        bigint incident_id FK
        varchar action_code
        varchar target_service_name
        varchar execution_mode
        varchar risk_level
        varchar blast_radius
        json parameters_json
        varchar rollback_action_code
        varchar policy_decision
        varchar policy_reason
        varchar idempotency_key UK
        varchar status
        int timeout_ms
        datetime created_at
    }

    recovery_approvals {
        bigint approval_id PK
        bigint action_id FK
        varchar status
        varchar requested_role
        varchar decided_by
        text rationale
        datetime expires_at
        datetime decided_at
        datetime created_at
    }

    recovery_executions {
        bigint rec_execution_id PK
        bigint action_id FK
        bigint rollback_of_id FK
        varchar idempotency_key UK
        varchar execution_mode
        varchar status
        int duration_ms
        text result_summary_redacted
        varchar executed_by
        datetime started_at
        datetime finished_at
    }

    recovery_verifications {
        bigint verification_id PK
        bigint rec_execution_id FK
        varchar status
        boolean health_check_passed
        boolean metrics_stable
        boolean invariants_passed
        json check_details_json
        varchar verified_by
        datetime started_at
        datetime finished_at
    }

    audit_events {
        bigint audit_id PK
        bigint incident_id FK
        varchar actor_id
        varchar actor_role
        varchar event_type
        varchar entity_type
        varchar entity_id
        varchar outcome
        json metadata_redacted
        varchar prev_hash
        varchar event_hash
        datetime created_at
    }
```

---

## 2. Entity Specifications

### 2.1 `services`
- **Purpose:** Canonical registry of `MyCineBook` target components (seeded from Phase 0 inventory).
- **Columns:** `service_id` (`BIGINT AUTO_INCREMENT PK`), `name` (`VARCHAR(64) NOT NULL UNIQUE`), `service_type` (`ENUM('GATEWAY','MICROSERVICE','FRONTEND','DATABASE','EXTERNAL') NOT NULL`), `port` (`INT NULL`), `gateway_route` (`VARCHAR(128) NULL`), `is_internal_only` (`BOOLEAN DEFAULT FALSE`), `criticality_tier` (`ENUM('LOW','MEDIUM','HIGH','CRITICAL') NOT NULL`), `dependency_names` (`JSON NOT NULL`), `health_status` (`ENUM('UP','DOWN','DEGRADED','UNKNOWN') DEFAULT 'UNKNOWN'`), `last_seen_at` (`DATETIME(3) NULL`), `created_at` (`DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)`).
- **Indexes:** `uk_services_name(name)`, `idx_services_tier(criticality_tier)`.
- **Retention:** Permanent (soft-deprecate unused entries).

### 2.2 `incidents`
- **Purpose:** Correlated incident container and lifecycle state machine.
- **Columns:** `incident_id` (`BIGINT PK`), `incident_key` (`VARCHAR(64) UNIQUE NOT NULL`), `title` (`VARCHAR(200) NOT NULL`), `severity` (`ENUM('LOW','MEDIUM','HIGH','CRITICAL') NOT NULL`), `status` (`ENUM('OPEN','INVESTIGATING','AWAITING_APPROVAL','REMEDIATING','VERIFYING','RESOLVED','ESCALATED','CLOSED') NOT NULL`), `primary_service_id` (`BIGINT NULL FK → services.service_id`), `correlation_window_key` (`VARCHAR(128) NULL`), `current_entropy` (`DECIMAL(6,4) NULL`), `top_confidence` (`DECIMAL(5,4) NULL`), `is_baseline_known` (`BOOLEAN DEFAULT FALSE`), `run_id` (`VARCHAR(64) NULL` — links to experiment manifest), `started_at`, `resolved_at`, `created_at`, `updated_at` (`DATETIME(3)`).
- **Constraints / Indexes:** `uk_incidents_key(incident_key)`, `idx_incidents_status_started(status, started_at DESC)`, `idx_incidents_service(primary_service_id)`, `idx_incidents_run(run_id)`.
- **Retention:** 180 days (export experiment runs to CSV/JSON first).

### 2.3 `anomalies`
- **Purpose:** Detected metric or log anomalies (values/scores only, not raw time series).
- **Columns:** `anomaly_id` (`BIGINT PK`), `service_id` (`BIGINT NOT NULL FK → services`), `incident_id` (`BIGINT NULL FK → incidents`), `signal_type` (`ENUM('METRIC','LOG','TRACE','BEHAVIORAL') NOT NULL`), `metric_or_event_key` (`VARCHAR(128) NOT NULL`), `detector_name` (`VARCHAR(64) NOT NULL`), `observed_value` (`DECIMAL(18,6) NULL`), `baseline_value` (`DECIMAL(18,6) NULL`), `anomaly_score` (`DECIMAL(8,4) NOT NULL`), `severity` (`ENUM('LOW','MEDIUM','HIGH','CRITICAL') NOT NULL`), `external_ref` (`VARCHAR(512) NULL` — PromQL/LogQL/trace reference), `detected_at` (`DATETIME(3) NOT NULL`), `created_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `idx_anomalies_service_time(service_id, detected_at DESC)`, `idx_anomalies_incident(incident_id)`.
- **Retention:** 30–60 days (local disk budget); retain linked experiment runs.

### 2.4 `evidence_references`
- **Purpose:** Structured pointers to telemetry, probe outputs, and invariant results, classified per candidate.
- **Columns:** `evidence_id` (`BIGINT PK`), `incident_id` (`BIGINT NOT NULL FK → incidents`), `candidate_id` (`BIGINT NULL FK → root_cause_candidates`), `source_type` (`ENUM('METRIC','LOG','TRACE','DEPENDENCY','INVARIANT','PROBE','CONFIG') NOT NULL`), `stance` (`ENUM('SUPPORTING','CONTRADICTING','MISSING') NOT NULL`), `external_system` (`ENUM('PROMETHEUS','LOKI','TEMPO','MYSQL_RO','HTTP_PROBE','INTERNAL') NOT NULL`), `external_ref` (`VARCHAR(512) NULL`), `payload_hash` (`CHAR(64) NULL` — SHA-256 of normalized snapshot), `summary_redacted` (`TEXT NOT NULL`), `weight_contribution` (`DECIMAL(6,4) NULL`), `is_available` (`BOOLEAN NOT NULL DEFAULT TRUE`), `observed_at` (`DATETIME(3) NOT NULL`), `created_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `idx_evidence_incident_stance(incident_id, stance)`, `idx_evidence_candidate(candidate_id)`.
- **Retention:** 90 days (align with incident retention).

### 2.5 `root_cause_candidates`
- **Purpose:** Ranked hypotheses per diagnosis iteration with interpretable score breakdown and probability.
- **Columns:** `candidate_id` (`BIGINT PK`), `incident_id` (`BIGINT NOT NULL FK → incidents`), `service_id` (`BIGINT NULL FK → services`), `cause_code` (`VARCHAR(64) NOT NULL`), `description` (`VARCHAR(255) NOT NULL`), `rank_position` (`INT NOT NULL`), `raw_score` (`DECIMAL(8,4) NOT NULL`), `probability` (`DECIMAL(6,5) NOT NULL`), `causal_status` (`ENUM('CORRELATED','INTERVENTION_SUPPORTED','EXPERIMENTALLY_VALIDATED') NOT NULL DEFAULT 'CORRELATED'`), `score_breakdown` (`JSON NOT NULL`), `iteration_no` (`INT NOT NULL DEFAULT 0`), `created_at` (`DATETIME(3) NOT NULL`).
- **Constraints / Indexes:** `CHECK (probability >= 0 AND probability <= 1)`, `uk_rcc_iter(incident_id, iteration_no, cause_code)`, `idx_rcc_incident_iter(incident_id, iteration_no, rank_position)`.
- **Retention:** 180 days.

### 2.6 `diagnostic_probes`
- **Purpose:** Allowlisted, strictly read-only probe definitions, costs, and outcome likelihoods $P(O_q \mid C)$.
- **Columns:** `probe_id` (`BIGINT PK`), `probe_code` (`VARCHAR(64) UNIQUE NOT NULL`), `name` (`VARCHAR(128) NOT NULL`), `target_service_id` (`BIGINT NULL FK → services`), `probe_type` (`ENUM('TCP_PORT','HTTP_GET','SQL_READONLY','CONFIG_CHECK','JMX_READ','LOG_QUERY','TRACE_QUERY') NOT NULL`), `is_read_only` (`BOOLEAN NOT NULL DEFAULT TRUE`), `parameter_schema` (`JSON NOT NULL`), `outcome_likelihoods` (`JSON NOT NULL`), `cost_weight` (`DECIMAL(8,4) NOT NULL`), `timeout_ms` (`INT NOT NULL DEFAULT 3000`), `cooldown_sec` (`INT NOT NULL DEFAULT 30`), `is_enabled` (`BOOLEAN NOT NULL DEFAULT TRUE`), `created_at` (`DATETIME(3) NOT NULL`).
- **Constraints:** `CHECK (is_read_only = TRUE)`, `CHECK (cost_weight > 0)`, `CHECK (timeout_ms BETWEEN 100 AND 15000)`.
- **Retention:** Permanent (versioned config).

### 2.7 `probe_executions`
- **Purpose:** Execution log for active observability probes, storing `Utility(q)` and entropy deltas.
- **Columns:** `execution_id` (`BIGINT PK`), `incident_id` (`BIGINT NOT NULL FK → incidents`), `probe_id` (`BIGINT NOT NULL FK → diagnostic_probes`), `evidence_id` (`BIGINT NULL FK → evidence_references`), `idempotency_key` (`VARCHAR(128) UNIQUE NOT NULL`), `selection_policy` (`ENUM('UNCERTAINTY_GUIDED','FIXED_SEQUENCE','ALL_PROBES','MANUAL') NOT NULL`), `utility_score` (`DECIMAL(10,6) NULL`), `entropy_before` (`DECIMAL(6,4) NULL`), `entropy_after` (`DECIMAL(6,4) NULL`), `outcome_label` (`VARCHAR(32) NULL`), `duration_ms` (`INT NULL`), `status` (`ENUM('PENDING','RUNNING','COMPLETED','TIMEOUT','FAILED','DENIED') NOT NULL`), `triggered_by` (`VARCHAR(64) NOT NULL`), `executed_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `uk_probe_exec_idem(idempotency_key)`, `idx_probe_exec_incident(incident_id, executed_at)`.
- **Retention:** 90 days.

### 2.8 `behavioral_invariants`
- **Purpose:** Declarative business-rule definitions mapped to verified `MyCineBook` invariants (`INV-1..11`).
- **Columns:** `invariant_id` (`BIGINT PK`), `invariant_code` (`VARCHAR(32) UNIQUE NOT NULL`), `name` (`VARCHAR(150) NOT NULL`), `target_service_id` (`BIGINT NULL FK → services`), `adapter_type` (`ENUM('SQL_READONLY','HTTP_GET','COMPOSITE') NOT NULL`), `check_spec_json` (`TEXT NOT NULL`), `severity` (`ENUM('LOW','MEDIUM','HIGH','CRITICAL') NOT NULL`), `is_baseline_known` (`BOOLEAN NOT NULL DEFAULT FALSE`), `timeout_ms` (`INT NOT NULL DEFAULT 3000`), `schedule_sec` (`INT NULL`), `is_enabled` (`BOOLEAN NOT NULL DEFAULT TRUE`), `version` (`INT NOT NULL DEFAULT 1`), `created_at` (`DATETIME(3) NOT NULL`).
- **Retention:** Permanent (versioned).

### 2.9 `invariant_evaluations`
- **Purpose:** Historical pass/fail results of invariant checks (no PII; only redacted row IDs/counts).
- **Columns:** `evaluation_id` (`BIGINT PK`), `invariant_id` (`BIGINT NOT NULL FK → behavioral_invariants`), `incident_id` (`BIGINT NULL FK → incidents`), `evidence_id` (`BIGINT NULL FK → evidence_references`), `status` (`ENUM('PASS','FAIL','UNKNOWN','ERROR') NOT NULL`), `violation_count` (`INT NOT NULL DEFAULT 0`), `redacted_sample_refs` (`JSON NULL`), `duration_ms` (`INT NULL`), `trigger_source` (`ENUM('SCHEDULED','ON_DEMAND','INCIDENT','VERIFICATION') NOT NULL`), `evaluated_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `idx_inv_eval_inv_time(invariant_id, evaluated_at DESC)`, `idx_inv_eval_incident(incident_id)`.
- **Retention:** 60–90 days.

### 2.10 `remediation_actions`
- **Purpose:** Proposed, allowlist-checked remediation actions with risk, blast radius, and policy decision.
- **Columns:** `action_id` (`BIGINT PK`), `incident_id` (`BIGINT NOT NULL FK → incidents`), `action_code` (`VARCHAR(64) NOT NULL`), `target_service_name` (`VARCHAR(64) NOT NULL`), `execution_mode` (`ENUM('SIMULATED','REAL') NOT NULL DEFAULT 'SIMULATED'`), `risk_level` (`ENUM('LOW','MEDIUM','HIGH','CRITICAL') NOT NULL`), `blast_radius` (`ENUM('SINGLE_SERVICE','SUBGRAPH','PLATFORM') NOT NULL`), `parameters_json` (`JSON NOT NULL`), `rollback_action_code` (`VARCHAR(64) NULL`), `policy_decision` (`ENUM('ALLOW_AUTO','REQUIRE_APPROVAL','DENY') NOT NULL`), `policy_reason` (`VARCHAR(255) NOT NULL`), `idempotency_key` (`VARCHAR(128) UNIQUE NOT NULL`), `status` (`ENUM('PROPOSED','AWAITING_APPROVAL','APPROVED','REJECTED','EXECUTED','VERIFIED','FAILED','ROLLED_BACK','DENIED') NOT NULL`), `timeout_ms` (`INT NOT NULL DEFAULT 15000`), `created_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `uk_rem_action_idem(idempotency_key)`, `idx_rem_action_incident(incident_id, status)`.
- **Retention:** 180 days.

### 2.11 `recovery_approvals`
- **Purpose:** Human approval records gating non-auto actions.
- **Columns:** `approval_id` (`BIGINT PK`), `action_id` (`BIGINT NOT NULL FK → remediation_actions`), `status` (`ENUM('PENDING','APPROVED','REJECTED','EXPIRED') NOT NULL`), `requested_role` (`VARCHAR(32) NOT NULL DEFAULT 'APPROVER'`), `decided_by` (`VARCHAR(64) NULL`), `rationale` (`TEXT NULL`), `expires_at` (`DATETIME(3) NOT NULL`), `decided_at` (`DATETIME(3) NULL`), `created_at` (`DATETIME(3) NOT NULL`).
- **Indexes:** `idx_approval_status_exp(status, expires_at)`, `idx_approval_action(action_id)`.
- **Retention:** 365 days.

### 2.12 `recovery_executions`
- **Purpose:** Execution records for simulated/gated actions and rollbacks.
- **Columns:** `rec_execution_id` (`BIGINT PK`), `action_id` (`BIGINT NOT NULL FK → remediation_actions`), `rollback_of_id` (`BIGINT NULL FK → recovery_executions.rec_execution_id`), `idempotency_key` (`VARCHAR(128) UNIQUE NOT NULL`), `execution_mode` (`ENUM('SIMULATED','REAL') NOT NULL`), `status` (`ENUM('RUNNING','SUCCEEDED','FAILED','TIMEOUT','ABORTED') NOT NULL`), `duration_ms` (`INT NULL`), `result_summary_redacted` (`TEXT NULL`), `executed_by` (`VARCHAR(64) NOT NULL`), `started_at` (`DATETIME(3) NOT NULL`), `finished_at` (`DATETIME(3) NULL`).
- **Indexes:** `uk_rec_exec_idem(idempotency_key)`, `idx_rec_exec_action(action_id)`.
- **Retention:** 365 days.

### 2.13 `recovery_verifications`
- **Purpose:** Mandatory post-recovery verification outcomes (health + metrics + invariants).
- **Columns:** `verification_id` (`BIGINT PK`), `rec_execution_id` (`BIGINT NOT NULL FK → recovery_executions`), `status` (`ENUM('RUNNING','PASSED','FAILED','INCONCLUSIVE') NOT NULL`), `health_check_passed` (`BOOLEAN NULL`), `metrics_stable` (`BOOLEAN NULL`), `invariants_passed` (`BOOLEAN NULL`), `check_details_json` (`JSON NOT NULL`), `verified_by` (`VARCHAR(64) NOT NULL`), `started_at` (`DATETIME(3) NOT NULL`), `finished_at` (`DATETIME(3) NULL`).
- **Indexes:** `idx_rec_ver_exec(rec_execution_id)`.
- **Retention:** 365 days.

### 2.14 `audit_events`
- **Purpose:** Append-only tamper-evident audit trail (hash-chained via `prev_hash` / `event_hash`).
- **Columns:** `audit_id` (`BIGINT PK`), `incident_id` (`BIGINT NULL FK → incidents`), `actor_id` (`VARCHAR(64) NOT NULL`), `actor_role` (`VARCHAR(32) NOT NULL`), `event_type` (`VARCHAR(64) NOT NULL`), `entity_type` (`VARCHAR(64) NOT NULL`), `entity_id` (`VARCHAR(64) NOT NULL`), `outcome` (`ENUM('SUCCESS','DENIED','FAILED','INFO') NOT NULL`), `metadata_redacted` (`JSON NOT NULL`), `prev_hash` (`CHAR(64) NULL`), `event_hash` (`CHAR(64) NOT NULL`), `created_at` (`DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)`).
- **Privileges:** Application DB user granted **`INSERT, SELECT` only** on `audit_events` (no `UPDATE`, `DELETE`, or `TRUNCATE`).
- **Indexes:** `idx_audit_incident_time(incident_id, created_at)`, `idx_audit_entity(entity_type, entity_id)`, `idx_audit_event_type(event_type, created_at)`.
- **Retention:** 365+ days (archive cold rows outside operational DB).

---

## 3. Data Privacy & Storage Hygiene
- Zero raw customer emails, passwords, JWTs, Razorpay keys, or `X-Internal-Api-Key` values are persisted anywhere in `aura_ops`.
- All `summary_redacted`, `redacted_sample_refs`, `result_summary_redacted`, and `metadata_redacted` fields pass through a centralized redaction sanitizer before insert.
- Raw metrics reside in Prometheus (3-day local retention), raw logs in Loki (3–7 day local retention), and traces in Tempo (24–72 hour local retention).


---

## Phase 13 Additive Migration (`0009_phase13_notifications` — NOT Applied to Live MySQL Without Approval)

- **`incident_notifications`**: `notification_id` (PK), `notification_uid` (UNIQUE), `incident_id` (FK → `incidents.incident_id`, `ON DELETE SET NULL`), `service_name`, `event_type`, `severity`, `title`, `summary_redacted`, `impact_summary`, `suspected_cause`, `recommended_action`, `recovery_risk`, `approval_required`, `approval_id`, `evidence_refs_json`, `destination_role`, `channel`, `delivery_status`, `attempts`, `max_attempts`, `last_error`, `next_retry_at`, `acknowledged_by`, `acknowledged_at`, `escalated_at`, `first_observed_at`, `dedup_key` (**UNIQUE** `uk_inc_notif_dedup`), `created_at`, `updated_at`. Indexes: `idx_inc_notif_unread_sev`, `idx_inc_notif_incident`, `idx_inc_notif_delivery`.
- **`notification_deliveries`**: `delivery_id` (PK), `notification_id` (FK → `incident_notifications.notification_id`, `ON DELETE CASCADE`), `channel`, `attempt_no`, `status` (`DELIVERED` | `ACCEPTED_TEST` | `FAILED` | `UNAVAILABLE`), `provider_message_id`, `error_redacted`, `attempted_at`. Index: `idx_notif_deliv_notif_time`.
- **Proposed least-privilege grants (after approved `alembic upgrade head`):**
  - `GRANT SELECT, INSERT, UPDATE ON aura_ops.incident_notifications TO 'aura_ops_app'@'%';`
  - `GRANT SELECT, INSERT ON aura_ops.notification_deliveries TO 'aura_ops_app'@'%';` (no `DELETE`, preserving delivery history).
- **Rollback:** `alembic downgrade 0008_realtime_service_health` drops both tables and their indexes cleanly (`ALEMBIC_0009_DDL_OK` verified on SQLite).
