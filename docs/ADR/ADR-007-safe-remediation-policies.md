# ADR-007: Allowlisted, Simulated-First Safe Remediation Policies

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
`MyCineBook` handles bookings, seat locks, and payments (`payment-service` + `booking-service`). Unrestricted automated remediation (shell commands, live Razorpay refunds, arbitrary DB edits) could cause irreversible data corruption or financial loss.

## Decision
Enforce a **fail-closed Safety Policy Engine** with:
1. Code-registered allowlist of typed remediation handlers (zero raw shell execution).
2. **`SIMULATED` mode as the strict default** in initial implementation phases; `REAL` mode disabled behind `AURA_ENABLE_REAL_REMEDIATION=false`.
3. Risk & blast-radius tiering with mandatory human `APPROVER` sign-off above `LOW` simulated actions.
4. Mandatory post-recovery verification (`health + metrics + invariants`) before marking `RESOLVED`.
5. Automatic rollback attempt (if safe) + `ESCALATED` state on verification failure.
6. Immutable hash-chained audit logging.

## Alternatives Considered
1. **Fully autonomous real restarts from Day 1:** Rejected — unsafe during early research and risks cascading outages on an 8 GB host.
2. **Pure recommendation / alert-only tool:** Rejected — fails to evaluate Contribution 4 (verified progressive remediation and rollback).

## Justification
Demonstrates the complete self-healing control loop rigorously while eliminating catastrophic blast radius during development and evaluation.

## Consequences
- **Positive:** Zero risk of destructive side effects during testing; clean evaluation of policy rejection & false-closure prevention (`B8` vs `Ours`).
- **Negative:** Live production recovery fidelity is deferred until explicitly opted in during a later phase.
