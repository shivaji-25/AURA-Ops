# AURA-Ops — Evidence Correlation & Classification (`EVIDENCE_CORRELATION.md`)

> **Last Updated:** 2026-12-24  
> **Modules:** `temporal_correlation.py`, `metric_analyzer.py`, `log_analyzer.py`, `trace_analyzer.py`, `evidence_evaluator.py`

---

## 1. Temporal Windowing & No-Leakage Guarantee

- **Pre-incident window:** `[incident_start - pre_minutes, incident_start]`
- **Incident window:** `[incident_start, incident_start + incident_minutes]`
- **Post-incident window:** `[incident_end, incident_end + post_minutes]`
- **`ONLINE` mode:** Enforces `analysis_cutoff = min(post_end, now_utc)` so future observations are strictly excluded.
- **`RETROSPECTIVE` mode:** Explicitly labeled for post-hoc evaluation using the full post-incident window.

---

## 2. Evidence Classification Rules

```mermaid
flowchart LR
    RAW["Multi-Modal Signals (Metrics, Logs, Traces, Anomalies)"] --> DEDUP["Deduplicate by (type, service, rule_id)"]
    DEDUP --> CLS{"Match Candidate Hypothesis"}
    CLS -->|"Matches failure condition"| SUP["SUPPORTING"]
    CLS -->|"Observed normal against failure"| CON["CONTRADICTING"]
    CLS -->|"Unavailable / Stale / Missing"| MIS["MISSING (Never Contradicting!)"]
    CLS -->|"Ambiguous / informational"| NEU["NEUTRAL"]
```

- **Log deduplication:** Repeated stack-trace lines collapse by `(service, category, normalized_signature)` so one exception burst is never counted multiple times as independent evidence.
- **Trace hygiene:** `/actuator/*` scrape spans are excluded; overlapping/parallel child intervals are merged via `merge_intervals` to avoid double-counting nested durations.
