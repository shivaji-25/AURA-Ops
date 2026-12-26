# System Overview Data Mapping Matrix (`SYSTEM_OVERVIEW_DATA_MAPPING.md`)

> **Last Verified:** 2026-12-26

| Dashboard Component | React Component / Hook | API Endpoint | Response Field(s) | Backend Service | Source (MySQL / Telemetry) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| Header Status Pill (`LIVE 3s` / `PAUSED` / `BACKEND UNREACHABLE`) | `OverviewPage` + `useLiveHealth` | `GET /api/v1/services/health/live` | `prometheus_available`, `snapshot_at` | `RealtimeHealthMonitor` | In-memory snapshot (`3s` monitor) | VERIFIED |
| KPI 1–4 (`Total`, `Healthy`, `Down`, `Degraded` + `Unknown`) | `OverviewPage` | `GET /api/v1/services/health/live` + `/overview/summary` | `counts.{total,healthy,down,degraded,recovering,unknown}` | `RealtimeHealthMonitor` / `OverviewService` | Prom `/api/v1/targets` (`3s`), `http_probe`, `mysql_ping` | VERIFIED |
| KPI 5 (`Active Incidents`) | `OverviewPage` | `GET /api/v1/overview/summary` | `incidents.{total,active,active_critical}` | `OverviewService` | MySQL `incidents` (`COUNT(*)`) | VERIFIED |
| KPI 6 (`Detected Anomalies`) | `OverviewPage` | `GET /api/v1/overview/summary` | `anomalies.{total,active}` | `OverviewService` | MySQL `anomalies` (`COUNT(*)`) | VERIFIED |
| KPI 7 (`Behavioral Coverage`) | `OverviewPage` | `GET /api/v1/overview/summary` | `invariants.{conclusive_coverage_pct,live_conclusive_count,total_registered}` | `OverviewService` | MySQL `behavioral_invariants` + `invariant_evaluations` | VERIFIED |
| KPI 8 (`Pending Approvals`) | `OverviewPage` | `GET /api/v1/overview/summary` | `approvals.pending` | `OverviewService` | MySQL `recovery_approvals` (`status='PENDING'`) | VERIFIED |
| 6 Performance Charts (`CPU`, `JVM Heap`, `Throughput`, `P95`, `Error Rate`, `DB Pool`) | `OverviewPage` (`MetricMiniChart`) | `GET /api/v1/telemetry/overview` | `series.*` | `TelemetryService` | Prometheus `/api/v1/query_range` | VERIFIED |
| Service Health Matrix (9 rows) | `OverviewPage` + `useLiveHealth` | `/services/health/live` + `/telemetry/overview` | `items[]` + `service_matrix[svc]` (`cpu_pct`, `heap_mb`, `req_rate`, `p95_ms`, `error_ratio_pct`) | `RealtimeHealthMonitor` + `TelemetryService` | Prom grouped PromQL + live probes | VERIFIED |
| Recent Incidents | `OverviewPage` | `GET /api/v1/overview/activity` | `recent_incidents[]` | `OverviewService` | MySQL `incidents` JOIN `services` | VERIFIED |
| Recent Anomalies | `OverviewPage` | `GET /api/v1/overview/activity` | `recent_anomalies[]` | `OverviewService` | MySQL `anomalies` JOIN `services` | VERIFIED |
| System Dependencies (8 items) | `OverviewPage` | `/services/health/live` + `/overview/summary` | `dependencies.*` | `RealtimeHealthMonitor` | `self`, `mysql_ping`, Prom, Grafana, Loki, Tempo, Alloy | VERIFIED |
| Pending Approvals | `OverviewPage` | `GET /api/v1/overview/activity` | `pending_approvals[]` | `OverviewService` | MySQL `recovery_approvals` JOIN `remediation_actions` | VERIFIED |
| Recent Application Errors (latest 5) | `OverviewPage` | `GET /api/v1/telemetry/overview` | `loki_status`, `recent_errors[]` | `TelemetryService` | Loki `/loki/api/v1/query_range` (`30s` cache, redacted) | VERIFIED |
| Grafana Navigation Button | `OverviewPage` | `GET /api/v1/telemetry/overview` | `grafana_url` | `TelemetryService` | `cinebook-app-obs` (`var-service`, `from`, `to`) | VERIFIED |
| Live Failure / Recovery Toasts | `LiveHealthToasts` + `useLiveHealth` | `GET /api/v1/services/health/live` | `recent_transitions[]` | `RealtimeHealthMonitor` | In-memory transition ring buffer (seeded on mount) | VERIFIED |
