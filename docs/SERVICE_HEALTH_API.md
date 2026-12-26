# Service Health REST API (`SERVICE_HEALTH_API.md`)

All endpoints require `VIEWER+` authentication unless noted (`ADMIN` for mutations).

| Method | Path | Role | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/services` | `VIEWER+` | List registered CineBook components from MySQL |
| `GET` | `/api/v1/services/graph` | `VIEWER+` | Return verified 9-node / 18-edge dependency graph |
| `GET` | `/api/v1/services/health/live` | `VIEWER+` | Cached real-time health snapshot (9 services, 8 deps, `impact_map`, `recent_transitions`) |
| `GET` | `/api/v1/services/health/summary` | `VIEWER+` | Grouped Prometheus metrics + `ServiceHealthEngine` evaluation (`3s` cache) |
| `GET` | `/api/v1/services/{service_id}` | `VIEWER+` | Single service metadata + upstream/downstream neighbors |
| `GET` | `/api/v1/services/{service_id}/health` | `VIEWER+` | Lightweight single-service live health snapshot + `potential_impact` |
| `GET` | `/api/v1/services/{service_id}/history?limit=30` | `VIEWER+` | Real persisted `SERVICE_HEALTH_CHANGED` transitions (`SCRAPE_AVAILABILITY`, no fabricated uptime) |
| `GET` | `/api/v1/services/{service_id}/details?window_minutes=15` | `VIEWER+` | Full 8-tab payload (live health, dependency health, 7 metric series, incidents, anomalies, redacted logs, traces, health history, deep-linked `grafana_url`) |
| `POST` | `/api/v1/services/sync` | `ADMIN` | Idempotent registry synchronization |
| `PATCH` | `/api/v1/services/{service_id}` | `ADMIN` | Update criticality tier / internal-only flag |
