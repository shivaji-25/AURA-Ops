# Module 05 — Root-Cause Analysis Dashboard (`RCA_DASHBOARD.md`)

> **Scope:** Module 05 — Root-Cause Analysis (`SIMULATION_ONLY` preserved; stopped before Module 06 — Evidence Explorer)

## Architecture
- **Frontend:** [RcaDashboardPage.jsx](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/pages/RcaDashboardPage.jsx) + [useRcaData.js](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/frontend/src/hooks/useRcaData.js)
- **Polling & Race Safety:**
  - Read-only summary + incident selector refresh every `10s` (pauses when hidden, refreshes on focus, halts on `401`).
  - **Never** executes `POST /api/v1/rca/analyze/{id}` automatically.
  - Rapid incident switching uses `AbortController` + monotonic sequence tokens so stale responses cannot overwrite the currently selected incident.
- **Dashboard Sections:**
  - **A. Header:** Incident, affected service, `diagnosis_status` (`UNANALYZED` / `UNCERTAIN` / `CORRELATED_LEAD` / `INSUFFICIENT_EVIDENCE`), ranker version, RBAC `Run Analysis` (`OPERATOR+`), `View Evidence`, `Open Diagnostics`, JSON/CSV export, deep-linked Grafana (`cinebook-app-obs`).
  - **B. KPIs (8 cards):** Global SQL totals across all persisted analyses (`total_analyses`, `incidents_analyzed`, `completed_analyses`, `inconclusive_analyses`, `avg_duration_ms`, `total_candidates`, `available_evidence_count`, active run duration). No fabricated accuracy numbers without ground-truth labels.
  - **C. Incident Selector:** Search, service/severity/status filters, pagination, live RCA status badges (zero hardcoded `incident_id=10`).
  - **D. Candidate Ranking & Chart:** Displays `HEURISTIC_SCORE` separately from probability (`N/A` unless empirically calibrated), `TIED` badges, `DEP-ONLY` filter toggle, supporting/contradicting/missing counts, and horizontal Recharts bar chart.
  - **E. Interactive Dependency Graph:** 9-node / 18-edge NetworkX graph with zoom/fit controls, live health colors, dashed amber ring on suspected candidates (distinct from confirmed root cause), solid runtime-observed vs dashed static edges, and cycle-count disclosure (`catalog-service` ↔ `booking-service`).
  - **F–G. Evidence Breakdown & Uncertainty Panel:** Tabbed `SUPPORTING` / `CONTRADICTING` / `MISSING` / `NEUTRAL` views + Shannon entropy (`initial`, `final`, `reduction` in bits), `belief_provenance`, executed probes, and stopping reason.
  - **H. Structured Explanation, Invariants & Recommendations:** Separates observed facts, correlations, hypotheses, and limitations; displays incident-linked invariants and `SIMULATION_ONLY` recommendations.
  - **I. Analysis History & Comparison:** Full iteration history with side-by-side rank/score diff via `GET /api/v1/rca/compare` and JSON/CSV report export.
