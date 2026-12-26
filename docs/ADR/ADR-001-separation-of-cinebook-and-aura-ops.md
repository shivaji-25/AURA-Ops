# ADR-001: Separation of `MyCineBook` and `AURA-Ops`

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
`MyCineBook/` is an existing friend's Spring Boot + React microservices project serving as the target system for AURA-Ops research. Modifying its business logic would violate project rules, contaminate experimental baselines, and tightly couple the AIOps platform to one target app.

## Decision
Keep `AURA-Ops` logically and physically separate from `MyCineBook/` (`backend/`, `frontend/`, `observability/`, `experiments/`, `tests/`, `docs/` at the workspace root). Communicate only via standard telemetry protocols, read-only SQL/HTTP probes, and isolated safety-gated adapters. Any future observability hooks inside `MyCineBook` (e.g., Actuator/Micrometer) will be strictly opt-in, minimal, and non-business-logic.

## Alternatives Considered
1. **Embed AIOps logic inside `MyCineBook` (e.g., new Spring Boot service):** Rejected — violates separation, increases JVM RAM overhead on 8 GB laptop, and prevents generalization to other apps.
2. **Fork and rewrite `MyCineBook`:** Rejected — risks introducing non-representative bugs and discards the authentic target system.

## Justification
Clean separation preserves target authenticity, enables controlled baseline vs. instrumented comparisons, and allows AURA-Ops to evolve independently.

## Consequences
- **Positive:** Zero risk to `MyCineBook` business logic; clean research framing; independent lifecycle.
- **Negative:** Requires explicit cross-boundary authentication (`CINEBOOK_RO_DB_USER`, separate `AURA_JWT_SECRET`) and cannot read internal JVM state unless JMX/Actuator/OTel is enabled.
