# System Overview API (`SYSTEM_OVERVIEW_API.md`)

All endpoints require `VIEWER+` authentication (HttpOnly cookie or Bearer JWT).

| Method | Path | Purpose | Cache / Notes | Measured Latency |
| :--- | :--- | :--- | :--- | :---: |
| `GET` | `/api/v1/services/health/live` | Cached real-time health snapshot (9 services, 8 dependencies, `impact_map`, `recent_transitions`, monitor stats) | In-memory snapshot (`3s` monitor) | `21–47 ms` |
| `GET` | `/api/v1/overview/summary` | True DB aggregate KPI counts + live health counts + dependencies (`SIMULATION_ONLY`) | Direct SQL `COUNT(*)` | `~71 ms` |
| `GET` | `/api/v1/overview/activity?limit=8` | Latest incidents, anomalies (joined with `service_name`), and pending approvals (joined with `RemediationAction`) | Direct SQL | `~72 ms` |
| `GET` | `/api/v1/telemetry/overview?service={svc}&window_minutes={5..1440}` | 6 time-series charts, grouped `service_matrix` (incl. `error_ratio_pct`, `heap_pct`), `loki_status`, latest 5 redacted errors, deep-linked `grafana_url` | `10s` overview cache, `30s` Loki cache | Cold `~1,382 ms` / Cached `~32 ms` |
| `GET` | `/health` | Backend readiness (`mysql`, `prometheus`, `loki`, `tempo`) | Public | `~1,785 ms` |
| `GET` | `/health/live` | Backend process liveness | Public | `~39 ms` |
| `GET` | `/` | Redirects (`307`) to `/docs` | Public | — |
| `GET` | `/favicon.ico` | Returns `204 No Content` | Public | — |
