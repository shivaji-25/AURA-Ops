# Service Health Verification Report (`SERVICE_HEALTH_VERIFICATION.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 02 — Service Health (reuses shared `RealtimeHealthMonitor` + `useLiveHealth`)

## 1. Live API Verification (`http://127.0.0.1:8000`)

| Endpoint | HTTP | Latency | Verified Output |
| :--- | :---: | :---: | :--- |
| `GET /api/v1/services/health/live` | `200` | `50.68 ms` | 9 services (`6 UP`, `3 DOWN`), 8 deps, `impact_map` |
| `GET /api/v1/services/health/summary` | `200` | `734.77 ms` | Grouped metrics + `ServiceHealthEngine` (`4 UP`, `3 DOWN`, `2 UNKNOWN` no-exporter) |
| `GET /api/v1/services/1/health` | `200` | `26.88 ms` | `api-gateway` `UP` with `POTENTIAL_IMPACT` (`booking-service`, `payment-service` `DOWN`) |
| `GET /api/v1/services/1/history?limit=10` | `200` | `33.77 ms` | `SCRAPE_AVAILABILITY`, real transitions list |
| `GET /api/v1/services/1/details?window_minutes=30` | `200` | `1,211.37 ms` | `step_sec=30`, deep-linked `grafana_url`, `15` traces, logs, history |
| `GET /api/v1/services/graph` | `200` | `30.91 ms` | `9` nodes, `18` directed edges |

## 2. Automated Tests
- **Targeted Python suite** (`test_module02_service_health.py`, `test_realtime_health_monitor.py`, `test_overview_module.py`, `test_module01_system_overview.py`, `test_health.py`): **`23 passed, 0 failed, 1 warning in 31.56s`**.
- **Full Python regression** (from Module 01 run prior to adding `/health` & `/history`): `114 passed, 10 failed` — all 10 explained by pre-existing `audit_events` fork (`547/548`) and 3 stopped CineBook containers (`booking-service`, `notification-service`, `payment-service` `Exited (143)`).
- **Frontend production build (`npm run build`):** **`2,878` modules built in `22.91s` (`exit 0`)**.
- **Frontend Vitest (`npm test -- --run`):** **`11 passed (11)` in `3.67s`** (`Duration: 20.15s`).
- **Browser screenshots:** Not captured (Chrome remote debugging `DevToolsActivePort` unavailable on host).
