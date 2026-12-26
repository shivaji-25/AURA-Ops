# ADR-006: Read-Only Registry & Utility-Based Active Diagnostic Probes

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
Always collecting deep diagnostics incurs excessive overhead, while running arbitrary diagnostic scripts creates severe security risks. AURA-Ops needs a safe, repeatable mechanism to implement Contribution 1 (`Utility(q) = [H(C|E) - E[H(C|E,q)]] / Cost(q)`).

## Decision
Represent every diagnostic probe as a **registered, strictly read-only allowlist entry** (`diagnostic_probes`) mapped to a typed Python executor (`TCP_PORT`, `HTTP_GET`, `SQL_READONLY`, `CONFIG_CHECK`, `JMX_READ`, `LOG_QUERY`, `TRACE_QUERY`). Select probes greedily via expected entropy reduction per unit cost with explicit stopping criteria (`tau_conf`, `tau_H`, budget `B_max`, `N_max`, `tau_min`). Seed likelihoods $P(O_q \mid C)$ from domain knowledge and calibrate empirically in Phase 4/5.

## Alternatives Considered
1. **Fixed diagnostic checklist:** Kept only as benchmark baseline (`B4`), not primary policy — wastes budget on uninformative checks.
2. **Always-on maximum telemetry:** Kept only as benchmark baseline (`B5`) — prohibitive overhead on 8 GB laptop.
3. **LLM-generated shell/SQL probes:** Rejected — unsafe, non-deterministic, injection-prone, and impossible to bound cost accurately.

## Justification
Combines formal decision-theoretic interpretability with hard read-only safety guarantees, timeouts, and cooldowns.

## Consequences
- **Positive:** Safe, auditable, fast (`< 200 ms` selection), directly testable against baselines.
- **Negative:** Initial likelihood matrix requires careful domain engineering and empirical calibration to avoid biased selection.
