# AURA-Ops — Module 03 Incident Monitoring (`INCIDENT_MONITORING.md`)

> **Last Updated:** 2026-12-26  
> **Scope:** Module 03 — Incident Monitoring (complete end-to-end backend, MySQL, APIs, React UI, live polling, CSV export, cross-module links).  
> **Remediation Mode:** `SIMULATION_ONLY`

---

## 1. Key Capabilities
- **Live Summary KPIs (full-dataset SQL aggregates):** Total, Open/Active, Critical, Investigating, Resolved, and MTTR (`N/A` when 0 resolved incidents).
- **6 Real-Data Charts (Recharts):** Incident Trend, Severity Distribution, Incidents by Service, Open vs Resolved, Incident Source, Resolution Duration Trend.
- **Filterable, Sortable, Server-Paginated Table:** Search (`ID`, `key`, `title`, `description`, `correlation_window_key`), Service, Severity, Status, Source, Date Range (`15m`, `1h`, `6h`, `24h`, `7d`, `All Time`), Clear Filters, CSV Export (formula-injection safe).
- **13-Tab Incident Details Panel (lazy-loaded on click):** Overview (with RBAC transition controls for `OPERATOR+`), Timeline, Anomalies, Metrics, Logs, Traces, Evidence, RCA, Diagnostics, Invariants, Recommendations (`SIMULATION_ONLY`), Verification (`SIMULATED_VERIFICATION`), Audit History.
- **Cross-Module Navigation:** Preserves the exact `incident_id` across RCA, Evidence, Active Diagnostics, Behavioral Validation, Recommendations, Approval Center, Recovery Verification, and Audit History (removed hardcoded `selectedIncidentId = 10` fallback).
- **Decoupled Tiered Polling (`useIncidentsData`):** `5s` filtered list, `15s` summary/charts, `AbortController`, visibility pause, focus refresh, `401` halt, `backendUnavailable` warning banner.

## 2. REST APIs (`backend/app/api/routes/incidents.py`)
- `GET /api/v1/incidents/summary` (`VIEWER+`)
- `GET /api/v1/incidents/export` (`VIEWER+`, CSV with spreadsheet formula neutralization)
- `GET /api/v1/incidents` (`VIEWER+`, enriched with `service_name`, `category`, `duration_seconds`, `evidence_count`, `has_rca`; zero N+1 via `batch_enrichment_maps`)
- `GET /api/v1/incidents/{incident_id}/timeline` (`VIEWER+`)
- `GET /api/v1/incidents/{incident_id}/details` (`VIEWER+`, 13-tab payload + deep-linked `grafana_url`)
- Preserved: `POST /incidents`, `GET /incidents/{id}`, `PATCH /incidents/{id}`, `PATCH /incidents/{id}/status`, `GET/POST /incidents/{id}/evidence`.
