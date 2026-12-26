# AURA-Ops — Uncertainty-Guided Active Observability (`ACTIVE_OBSERVABILITY.md`)

> **Last Updated:** 2026-12-24  
> **Phase:** Phase 7 — Primary Proposed Research Contribution  
> **Core Rule:** Cold-start beliefs and expert outcome priors are explicitly labeled (`PRIOR_BASED` / `HEURISTIC` / `EXPERT_PRIOR`) and **never** claimed as experimentally calibrated probabilities or global novelty.

---

## 1. Active Diagnostic Loop Architecture

```mermaid
flowchart TB
    INC["Incident + Phase 6 RCA Candidates"] --> BEL["BeliefEstimator (PRIOR_BASED / HEURISTIC)"]
    BEL --> ENT["Shannon Entropy H(C|E) & Margin"]
    ENT --> STOP{"Stopping Policy Met?"}
    STOP -->|"Yes (target/budget/max_probes)"| DONE["Persist Session & Report (May Be Unresolved)"]
    STOP -->|"No"| REG["ProbeRegistry (6 Read-Only Probes)"]
    REG --> ELIG["Safety & Eligibility Allowlist Filter"]
    ELIG --> IG["Expected Information Gain IG(q)"]
    IG --> UTIL["Utility(q) = IG(q) / Cost(q)"]
    UTIL --> EXEC["ReadOnlyProbeExecutor (Bounded Timeout & Redaction)"]
    EXEC --> UPD["Bayesian Belief Update (No Double-Counting)"]
    UPD --> ENT
```

---

## 2. Submodules (`backend/app/diagnostics/`)

- `belief_estimator.py` — Uniform / temperature-scaled softmax with explicit provenance (`PRIOR_BASED`, `HEURISTIC`, `EMPIRICALLY_ESTIMATED`, `CALIBRATED`).
- `entropy.py` — Shannon entropy $H(C|E)$, max entropy, normalized entropy, top-two margin.
- `probe_base.py` & `probe_registry.py` — Strictly read-only allowlisted probes distinguishing `ADDITIONAL_TELEMETRY` from `ACTIVE_CHECK`.
- `outcome_model.py` — Versioned `EXPERT_PRIOR` outcome likelihood tables $P(o \mid c, q)$ (returns `LIKELIHOOD_UNAVAILABLE` if absent).
- `information_gain.py` — Predictive distribution $P(o \mid E, q)$, posterior entropies, and $IG(q)$.
- `cost_estimator.py` — Normalized strictly positive estimated & measured costs.
- `eligibility.py` & `probe_selector.py` — Safety-gated selection supporting `IG_OVER_COST`, `IG_ONLY`, `COST_ONLY`, `FIXED_ORDER`, and seeded `RANDOM`.
- `probe_executor.py` — Bounded read-only adapter execution with secret redaction.
- `belief_updater.py` — Bayes rule update allowing entropy to **increase** after unexpected observations.
- `stopping_policy.py` — Conservative budget, probe-count, time, min-IG, and single-candidate stopping.
- `evaluation.py` — Brier score & multi-strategy comparison utilities for Phase 11/12.
