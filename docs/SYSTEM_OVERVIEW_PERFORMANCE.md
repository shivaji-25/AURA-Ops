# System Overview Performance Report (`SYSTEM_OVERVIEW_PERFORMANCE.md`)

> **Measured:** 2026-12-26 on local Windows development host (`127.0.0.1`).

| Metric | Before | After | Change |
| :--- | :---: | :---: | :---: |
| Cold `GET /api/v1/telemetry/overview` | `2,113.06 ms` | `1,381.82 ms` (`auth-service, 30m`) / `1,423.19 ms` (`catalog-service, 60m`) | **~33–35% faster** |
| Cached `GET /api/v1/telemetry/overview` | `18–32 ms` | `26–32 ms` | Stable |
| Prometheus queries per cold overview | `~29` (previously reported) | **`13`** (`6` grouped + `7` range) | **~55% fewer** |
| `GET /api/v1/services/health/live` | *Did not exist* | **`21–47 ms`** (0 upstream calls) | New lightweight path |
| `GET /api/v1/overview/summary` | *Did not exist* | **`71.15 ms`** (exact SQL aggregates) | New lightweight path |
| `GET /api/v1/overview/activity` | *Did not exist* | **`72.37 ms`** | New lightweight path |
| Loki error query frequency | Every overview cache miss | **`30s` server cache** | Reduced Loki load |
| Health monitor Python RSS | N/A | **`~206.6 MB`** (full FastAPI + ML stack) | Lightweight |
| Prometheus container memory | — | **`49.19 MiB` / `8.25%` CPU** (at `3s` scrape) | Laptop-friendly |

Key optimizations applied:
- Parallelized Prometheus, Loki, Tempo, and Grafana health probes inside `TelemetryService.get_overview()`.
- Persistent keep-alive `httpx.Client` for Grafana `/api/health`.
- Grouped PromQL instant queries for all 7 Spring Boot services in `service_matrix`.
- Separate lightweight endpoints so `3s` health & `10s` KPI refreshes never trigger Loki, Tempo, or range PromQL queries.
