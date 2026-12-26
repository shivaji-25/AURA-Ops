# AURA-Ops — Root-Cause Analysis Engine (`ROOT_CAUSE_ANALYSIS.md`)

> **Last Updated:** 2026-12-24  
> **Phase:** Phase 6 — Evidence-Supported Root-Cause Analysis  
> **Core Rule:** Correlation and dependency proximity **never** prove causation; heuristic ranking scores are **not** calibrated probabilities.

---

## 1. RCA Processing Pipeline

```mermaid
flowchart TB
    INC["IncidentContext (AUTO_DETECTED or MANUAL_TEST)"] --> CG["CandidateGenerator (11 Categories + UNKNOWN_CAUSE)"]
    GRAPH["NetworkX ServiceDependencyGraph (9 Nodes, 18 Edges, Cycles Handled)"] --> CG
    INC --> WIN["TemporalCorrelationWindow (ONLINE No-Leakage / RETROSPECTIVE)"]
    WIN --> MA["MetricEvidenceAnalyzer (Prometheus)"]
    WIN --> LA["LogEvidenceAnalyzer (Loki + Stack Deduplication)"]
    WIN --> TA["TraceEvidenceAnalyzer (Tempo, Actuator Filtered)"]
    MA & LA & TA & CG --> EV["EvidenceEvaluator (SUPPORTING / CONTRADICTING / MISSING / NEUTRAL)"]
    EV --> RK["RankingEngine (Deterministic Heuristic Score + Ties)"]
    RK --> EXP["ExplanationGenerator (OBSERVED_FACT / CORRELATION / HYPOTHESIS)"]
    EXP --> DB[("MySQL aura_ops: rca_analyses + root_cause_candidates (Versioned)")]
    EXP -.-> P7["Phase 7 Integration Boundary: Probabilities, Entropy H(C|E), Active Probes"]
```

---

## 2. Incident-to-RCA Sequence

```mermaid
sequenceDiagram
    participant Op as Operator / API Client
    participant API as FastAPI (/api/v1/rca/analyze/{id})
    participant Svc as RcaService (Inflight Guard)
    participant Eng as RcaEngine
    participant DB as MySQL aura_ops

    Op->>API: POST /api/v1/rca/analyze/{incident_id}
    API->>Svc: run_analysis (checks _inflight_incidents)
    Svc->>DB: Load IncidentContext (anomalies, evidence, disagreements)
    Svc->>Eng: Generate candidates + fetch Prom/Loki/Tempo + evaluate + rank
    Eng-->>Svc: RcaAnalysisOutput (timings, explanation, ranked candidates)
    Svc->>DB: Persist versioned rca_analyses (iteration_no+1) + root_cause_candidates
    Svc->>DB: Append SHA-256 audit_event (RCA_ANALYZED)
    Svc-->>Op: RcaFullResponse (analysis + ranked candidates)
```

---

## 3. Supported Candidate Categories (`candidate_generator.py`)

1. `CPU_SATURATION`
2. `MEMORY_PRESSURE`
3. `DB_POOL_EXHAUSTION`
4. `SLOW_DATABASE`
5. `DOWNSTREAM_LATENCY`
6. `SERVICE_UNAVAILABLE`
7. `NETWORK_DELAY`
8. `APP_EXCEPTION`
9. `EXCESSIVE_LOAD`
10. `DEPENDENCY_FAILURE`
11. `UNKNOWN_CAUSE` (explicit fallback whenever evidence is insufficient or ambiguous)

---

## 4. Phase 7 Integration Boundary

- Every `root_cause_candidates` row reserves `probability = NULL` (strictly deferred to Phase 7 Bayesian / entropy uncertainty estimation).
- Every candidate emits `unresolved_questions_json` listing missing evidence modalities (`METRIC`, `LOG`, `TRACE`) to feed Phase 7 active diagnostic probe selection.
- `claims.EXPERIMENTALLY_VALIDATED_CAUSE` remains strictly empty (`[]`) in Phase 6 until controlled fault-injection experiments run in **Phase 11/12**.
