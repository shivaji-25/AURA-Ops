# ADR-003: MySQL Persistence for AURA-Ops Metadata

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
AURA-Ops needs transactional relational storage for 14 normalized entities (`services`, `incidents`, `anomalies`, `evidence_references`, `root_cause_candidates`, `diagnostic_probes`, `probe_executions`, `behavioral_invariants`, `invariant_evaluations`, `remediation_actions`, `recovery_approvals`, `recovery_executions`, `recovery_verifications`, `audit_events`). `MyCineBook` already requires MySQL `8.0`.

## Decision
Use **MySQL `8.0`** with a logically isolated schema (`aura_ops`) and dedicated least-privilege credentials. On 8 GB RAM laptops, host `aura_ops` inside the existing MySQL `8.0` server rather than running a second RDBMS daemon. Use SQLAlchemy ORM so unit tests can use SQLite and larger hosts can switch `AURA_DB_URL` to a dedicated MySQL instance.

## Alternatives Considered
1. **Separate PostgreSQL container:** Rejected for 8 GB local-first development — adds ~200–400 MB RAM and a second database engine to operate.
2. **SQLite only:** Rejected as primary canonical DB — lacks multi-writer robustness, `ENUM`/`JSON`/per-table `INSERT`-only grant enforcement for `audit_events`.
3. **MongoDB / document DB:** Rejected — weakens foreign-key integrity and unique idempotency constraints needed for safe remediation.

## Justification
Reuses existing MySQL `8.0` infrastructure with zero extra daemon RAM, enforces strict relational/unique/RBAC guarantees, and avoids storing raw telemetry in MySQL (metadata & references only).

## Consequences
- **Positive:** Zero extra DB daemon overhead; strong ACID & idempotency guarantees; per-table `INSERT`-only grant for `audit_events`.
- **Negative:** Requires careful schema isolation and least-privilege user creation (never reuse `MyCineBook` root credentials).
