# AURA-Ops Complete Database Audit

## 1. Connection & Pooling Architecture (`backend/app/database/connection.py`)
- **Engine Lifecycle:** `@lru_cache(maxsize=1)` guarantees a single SQLAlchemy `Engine` per process (`get_engine()`).
- **Pool Settings:** `pool_pre_ping=True`, `pool_size=db_pool_size` (`5`), `max_overflow=db_max_overflow`, `pool_recycle=pool_recycle_sec`, `pool_timeout=pool_timeout_sec`.
- **Session Lifecycle:** `get_db()` yields a session, rolls back on exception, and closes in `finally`.
- **Read-Only Evidence Pool:** `ReadOnlyEvidenceDbAdapter` uses a separate bounded pool (`pool_size=2`, `max_overflow=1`, `MAX_EXECUTION_TIME`) restricted to `aura_ops_ro_views.*`.

## 2. Entity-Relationship Diagram (Verified `aura_ops` Schema)
```mermaid
erDiagram
    services ||--o{ incidents : primary_service_id
    services ||--o{ anomalies : service_id
    services ||--o{ evidence_references : service_id
    services ||--o{ behavioral_invariants : target_service_id
    incidents ||--o{ anomalies : incident_id
    incidents ||--o{ evidence_references : incident_id
    incidents ||--o{ rca_analyses : incident_id
    incidents ||--o{ diagnostic_sessions : incident_id
    incidents ||--o{ remediation_actions : incident_id
    incidents ||--o{ recovery_approvals : incident_id
    incidents ||--o{ recovery_executions : incident_id
    incidents ||--o{ audit_events : incident_id
    rca_analyses ||--o{ root_cause_candidates : analysis_ref_id
    diagnostic_sessions ||--o{ probe_executions : session_ref_id
    behavioral_invariants ||--o{ invariant_evaluations : invariant_id
    remediation_actions ||--o{ recovery_approvals : action_id
    remediation_actions ||--o{ recovery_executions : action_id
    recovery_executions ||--o{ recovery_verifications : rec_execution_id
```

## 3. Data Integrity & EXPLAIN Audit
- **Foreign Keys:** `0` orphaned rows across all `27` FK constraints (`orphan_*` = `0`).
- **Duplicates:** `0` duplicate service names, `0` duplicate `incident_key`s.
- **Confirmed Bug DB-01 (Fixed):** `AuditService.record()` lacked serialization around `get_latest_event()` + `append()`, which caused a concurrent hash-chain fork at `audit_id=547`/`548` (`07:47:12Z`). Fixed with `_audit_thread_lock` + MySQL `GET_LOCK('aura_ops_audit_chain', 5)`. Historical `audit_events` preserved intact without tampering.
- **Confirmed Performance Observation DB-02 (Proposed):** `EXPLAIN SELECT * FROM incidents WHERE status='OPEN' ORDER BY started_at DESC LIMIT 50` uses `type=ALL` (`Using where; Using filesort`, `58` rows). Proposed additive index `idx_incidents_status_started(status, started_at)` documented in `DATABASE_BACKUP_AND_RESTORE.md` awaiting migration approval.
