# Module 02: Service Health Audit & Gap Resolution (`MODULE_02_SERVICE_HEALTH_AUDIT.md`)

> **Last Updated:** 2026-12-26  
> **Scope:** Module 02 — Service Health (reuses shared Module 01 `RealtimeHealthMonitor`, `useLiveHealth`, `LiveHealthToasts`, and `TelemetryService`).  
> **Remediation Mode:** `SIMULATION_ONLY`

---

## 1. Previous Gaps Discovered
1. **No dedicated per-service live health or persisted transition history API:** `GET /api/v1/services/{id}/health` and `GET /api/v1/services/{id}/history` did not exist.
2. **Enriched `/details` gaps:** `grafana_url` lacked `from=now-{window}m&to=now`; `jvm_threads_live` used hardcoded `step_sec=60`; missing `health_live`, `dependency_health` (upstream/downstream live statuses + `potential_impact`), and `health_history`.
3. **Table view lacked column sorting** and explicit `health_reason` tooltips.
4. **Card view lacked CPU/memory utilization bars, request rate, P95 latency, error rate, incident count, and last checked time.**
5. **View mode toggle lacked explicit `Graph` focus mode** and the dependency graph lacked a **selected node summary panel**.
6. **Service Details tabs polish:** Missing `5m`/`30m`/`24h` time ranges, live upstream/downstream badges + `POTENTIAL_IMPACT` alert, exact `incident_id` navigation on Incidents tab, text search on redacted Logs tab, slow-trace badge on Traces tab, and real persisted transitions table on Health History tab.
7. **`ServiceHealthPage` polled grouped metrics at `30s`** inside generic `loadAll` instead of a crisp `15s` timer paired with the shared `3s` live health snapshot.

## 2. Corrections Implemented
- **Backend (`backend/app/api/routes/services.py`):** Added `GET /api/v1/services/{id}/health` and `GET /api/v1/services/{id}/history` (reading real `SERVICE_HEALTH_CHANGED` rows from append-only `audit_events`); enriched `GET /api/v1/services/{id}/details` with `health_live`, `dependency_health`, `health_history`, `step_sec`, and deep-linked `grafana_url`.
- **Frontend (`frontend/src/pages/ServiceHealthPage.jsx`, `App.jsx`, `api.js`):** Added sortable table columns, enriched Service Cards (`MeterBar`s + Req/s/P95/Err/Incidents), `Table`/`Cards`/`Graph` toggle, selected node info strip with upstream/downstream + `POTENTIAL_IMPACT`, `5m/15m/30m/1h/6h/24h` range selector, all 8 upgraded Service Details tabs, and `15s` metric summary polling + `3s` shared live health updates.
