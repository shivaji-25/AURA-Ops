# AURA-Ops — Behavioral Integration (`BEHAVIORAL_INTEGRATION.md`)

> **Phase:** Phase 12C (`12C-02`, `12C-03`, `12C-05`)  
> **Status:** Implemented & verified (live DB-dependent invariants still await explicit RO-DB approval under `12C-06`).

---

## 1. End-to-End Behavioral Correlation Pipeline

```text
Behavioral Invariant Rule Evaluation (INV-01..INV-11)
        │
        ├── PASSED ─────────────────► CONTRADICTING RCA evidence (no incident)
        ├── INSUFFICIENT_EVIDENCE ──► MISSING RCA evidence (no false incident)
        ├── NOT_EVALUATED ──────────► NEUTRAL RCA evidence (no incident)
        └── FAILED ─────────────────► EvidenceReference (INVARIANT)
                                           │
                                           ▼
                                      Anomaly (detector_name="INVARIANT", dedup_key)
                                           │
                                           ▼
                                      Incident (cooldown-deduplicated)
                                           │
                                           ▼
                              IncidentAnalyzer (loads InvariantEvaluation)
                                           │
                                           ▼
                              EvidenceEvaluator + map_evaluation_rows_to_rca_evidence()
                                  (SUPPORTING/CONTRADICTING/MISSING/NEUTRAL; is_symptom_only=True)
                                           │
                                           ▼
                              RankingEngine (`ranker-v1.1`, compares against `ranker-v1.0` baseline)
                                           │
                                           ▼
                              DiagnosticsService (9 probes: 6 operational + 3 behavioral)
                                  (behavioral probes stay LIKELIHOOD_UNAVAILABLE; hints surfaced)
                                           │
                                           ▼
                              RemediationService (SIMULATION_ONLY recommendations)
```

---

## 2. RCA Integration Details (`12C-02`)

- **Source Loader:** [incident_analyzer.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/incident_analyzer.py) loads real `InvariantEvaluation` records linked by `incident_id` or matching `affected_services` within `[started_at - 15m, started_at + 20m]` (latest snapshot per `(invariant_code, service_name, workflow_ref)`, limit `50`).
- **Evidence Mapping:** [rca_integration.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/invariants/rca_integration.py) provides `map_evaluation_rows_to_rca_evidence()`, preserving all 4 stances (`SUPPORTING`, `CONTRADICTING`, `MISSING`, `NEUTRAL`), suppressing duplicate keys, and explicitly tagging `is_symptom_only=True`.
- **Candidate Generation:** [candidate_generator.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/candidate_generator.py) instantiates behavioral symptom hypotheses (`DATA_CONSISTENCY_VIOLATION`, `CROSS_SERVICE_TX_MISMATCH`, `AUTHORIZATION_POLICY_BYPASS`, etc.) **only** when real `InvariantEvaluation` records exist in `IncidentContext`. Historical operational-only incidents retain identical candidate sets.
- **Versioned Ranking Baseline:** [ranking_engine.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/rca/ranking_engine.py) preserves **`ranker-v1.0`** untouched (`include_invariants=False`). When behavioral invariant evidence exists, `RcaService` executes **`ranker-v1.1`** (`SOURCE_WEIGHTS["INVARIANT"] = 0.75`, strictly below traces `1.0`, metrics `0.9`, logs `0.85`, and anomalies `0.8`) and embeds **`explanation_json.baseline_comparison_ranker_v1`** for side-by-side comparison.
- **Epistemic Discipline:** Behavioral invariant violations are **observed symptoms**, never treated automatically as proven root causes.

---

## 3. Active Diagnostics Integration Details (`12C-03`)

- **Registry Separation:**
  - `ProbeRegistry()` returns the original **`6`** Phase 7 operational probes (backward compatible).
  - `ProbeRegistry.with_behavioral_probes()` returns **`9`** strictly read-only probes (`6` operational + `3` behavioral: `probe_gateway_internal_block`, `probe_showtime_overlap`, `probe_booking_reviews`).
- **Mandatory Gates:** [eligibility.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/diagnostics/eligibility.py) and [probe_executor.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/diagnostics/probe_executor.py) enforce:
  - `is_read_only == True`
  - `estimated_cost > 0.0` (`INVALID_NON_POSITIVE_COST`)
  - `timeout_sec > 0.0` and `timeout_sec <= remaining_time_sec`
  - `ROLE_RANK` permission checks
  - `BEHAVIORAL_API` source availability
  - Per-minute sliding-window rate limiting (`RATE_LIMITED`)
  - Cooldown & budget remaining enforcement
- **Honest Uncertainty:** None of the 3 behavioral probes have calibrated empirical likelihood tables yet. `ProbeSelector` returns `eligible=False`, `exclusion_reason="LIKELIHOOD_UNAVAILABLE"`, `expected_information_gain=None`, and `utility=None`. No probabilities are invented. `DiagnosticsService.get_uncertainty()` and `get_utilities()` expose `behavioral_probe_hints` for any `INSUFFICIENT_EVIDENCE` invariants on the incident/service.

---

## 4. Blocked Evidence Permissions (Honest Status)

- `INV-01`, `INV-02`, `INV-03`, `INV-04`, `INV-05`, `INV-07`, `INV-10`, and `INV-11` remain **`INSUFFICIENT_EVIDENCE`** against live MyCineBook schemas until `observability/sql/ro_evidence_views_proposal.sql` receives explicit developer approval.
- Actual `information_schema.COLUMNS` verification confirmed `cinebook_booking.booking` has **no `cancelled_at` column**, so `INV-05` additionally requires `booking-service` cancellation logs.
