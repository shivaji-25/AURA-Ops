# Module 01: System Overview Audit (`MODULE_01_SYSTEM_OVERVIEW_AUDIT.md`)

> **Last Updated:** 2026-12-26  
> **Scope:** Module 01 — System Overview + shared real-time health, overview API, and observability integration.  
> **Remediation Mode:** `SIMULATION_ONLY`

---

## 1. Root Causes & Gaps Discovered

1. **Startup-only MySQL service health sync:** `services.health_status` and `services.last_seen_at` were updated only once at FastAPI startup. Stopped CineBook containers continued displaying `UP` in MySQL (live proof: `payment-service` was `down` in Prometheus while frozen at `UP` in MySQL).
2. **Only 6 KPI cards (missing separate Healthy / Down / Degraded cards):** Previous `OverviewPage` combined counts instead of showing all 8 required KPI cards (`Total Services`, `Healthy`, `Down`, `Degraded`, `Active Incidents`, `Anomalies`, `Behavioral Coverage`, `Pending Approvals`).
3. **Missing Sections E & F (`Recent Incidents` & `Recent Anomalies`):** Neither panel existed on `OverviewPage`.
4. **Incomplete Service Health Matrix:** Missing `Error Ratio %`, `Last Checked`, and `View Details` navigation; `service_matrix` did not compute `error_ratio_pct`.
5. **Truncated counts & missing `RemediationAction` join:** `OverviewPage` previously derived `OPEN` incident and `PENDING` approval counts from paginated first-page slices; approvals lacked `action_code`, `target_service`, and `risk_level`.
6. **Coupled 30s polling & missing time ranges:** Everything polled together every `30s`; only `15m`, `1h`, and `6h` ranges existed; Grafana links lacked `var-service` and `from/to`.
7. **Slow cold overview (`2,113.06 ms`, `~29` PromQL calls previously):** Sequential dependency probes and uncached Loki error queries added latency on every overview load.

## 2. Corrections Implemented

- **Shared `RealtimeHealthMonitor` (`3s` non-overlapping loop):** Tracks `lastScrape` timestamps, `2`-check failure/recovery confirmation, MySQL outage queue/reconciliation, deduplicated `AUTO_DETECTED` availability incidents, and `SERVICE_HEALTH_CHANGED` audit events.
- **New modular overview APIs:** `GET /api/v1/overview/summary` (SQL aggregates + live snapshot, `71 ms`) and `GET /api/v1/overview/activity` (joined recent incidents, anomalies, and pending approvals, `72 ms`).
- **Optimized `TelemetryService.get_overview()`:** Parallel dependency probes (`keep-alive` Grafana client), `13` PromQL calls (`6` grouped matrix queries incl. `error_ratio_pct` & `heap_pct` + `7` range queries), `30s` Loki error cache, explicit `loki_status` (`UP` / `UNAVAILABLE` / `QUERY_FAILED`), and deep-linked `grafana_url` with `var-service` and `from/to`.
- **Tiered React polling (`useLiveHealth` `3s` + `useOverviewData` `10s/15s`):** `AbortController`, visibility pause, focus refresh, `401` halt, backend-unreachable alert banner, deduplicated live notifications.
- **Complete 9-section `OverviewPage`:** Sections A–I matching spec (`5m`, `15m`, `30m`, `1h`, `6h`, `24h`; 8 clickable KPI cards; 6 charts; enriched Service Health Matrix; Recent Incidents; Recent Anomalies; 8 System Dependencies; Pending Approvals; latest 5 redacted Loki errors).
