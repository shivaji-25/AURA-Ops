# Module 01: System Overview Data Accuracy Verification Matrix

| KPI / Component | Frontend File & State | Backend API & Field | DB Table / Telemetry Source | DB / Metric Value | API Value | Status |
|---|---|---|---|---|---|---|
| **Registered Services** | `MonitoringPages.jsx` (`data.services.length`) | `GET /api/v1/services` (`total`) | `aura_ops.services` (`COUNT(*)`) | `9` (`7` UP, `2` UNKNOWN) | `total=9`, `items=9` (`29.0 ms`) | VERIFIED |
| **Healthy Services (UP)** | `MonitoringPages.jsx` (`health_status === 'UP'`) | `GET /api/v1/services` (`items[].health_status`) | `aura_ops.services` (`GROUP BY health_status`) | `7` UP, `2` UNKNOWN | `7` UP, `2` UNKNOWN | VERIFIED |
| **Incidents Tracked** | `MonitoringPages.jsx` (`data.incidentsTotal`) | `GET /api/v1/incidents?limit=10` (`total`) | `aura_ops.incidents` (`COUNT(*)`) | `58` (`58` OPEN) | `total=58`, `items=10` (`36.6 ms`) | VERIFIED |
| **Detected Anomalies** | `MonitoringPages.jsx` (`data.anomaliesTotal`) | `GET /api/v1/anomalies?limit=10` (`total`) | `aura_ops.anomalies` (`COUNT(*)`) | `48` | `total=48`, `items=10` (`41.3 ms`) | VERIFIED |
| **Behavioral Coverage** | `MonitoringPages.jsx` (`invariantsSummary`) | `GET /api/v1/invariants/summary` (`conclusive_coverage_pct`) | `aura_ops.behavioral_invariants`, `invariant_evaluations` | `11` registered, `319` evals | `total_registered=11` (`62.1 ms`) | VERIFIED |
| **Pending Approvals** | `MonitoringPages.jsx` (`approvals` `PENDING`) | `GET /api/v1/approvals?limit=20` | `aura_ops.recovery_approvals` (`status='PENDING'`) | `0` (`14` `APPROVED`) | `list_len=14`, `0` `PENDING` (`81.6 ms`) | VERIFIED |
| **Performance Charts & Matrix** | `MonitoringPages.jsx` (`telemetryOverview`) | `GET /api/v1/telemetry/overview` | Prometheus + Loki + Tempo | `prom=True, loki=True, tempo=True` | `matrix_svcs=7` (`2157.4 ms`) | VERIFIED |
| **Dependencies Health** | `MonitoringPages.jsx` (`healthStatus`) | `GET /health` (`dependencies`) | MySQL + Prom + Loki + Tempo | All reachable | `status='ok'` (`1893.6 ms`) | VERIFIED |
