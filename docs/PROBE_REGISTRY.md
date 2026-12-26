# AURA-Ops — Diagnostic Probe Registry (`PROBE_REGISTRY.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/diagnostics/probe_registry.py`

| Probe Code | Kind | Adapter | Est. Cost | Cooldown | Timeout | Purpose |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `probe_hikari_pool` | `ADDITIONAL_TELEMETRY` | `PROMETHEUS` | `1.2` | `30s` | `5s` | HikariCP active/max pool utilization |
| `probe_jvm_resources` | `ADDITIONAL_TELEMETRY` | `PROMETHEUS` | `1.3` | `30s` | `5s` | Process CPU ratio, JVM heap, live threads |
| `probe_http_error_dist` | `ADDITIONAL_TELEMETRY` | `PROMETHEUS` | `1.1` | `30s` | `5s` | 1m HTTP 4xx/5xx error rate & request rate |
| `probe_exception_logs` | `ADDITIONAL_TELEMETRY` | `LOKI` | `1.8` | `45s` | `5s` | Recent redacted `ERROR` logs |
| `probe_detailed_traces` | `ADDITIONAL_TELEMETRY` | `TEMPO` | `2.5` | `60s` | `5s` | Non-Actuator business traces & SQL spans |
| `probe_service_health` | `ACTIVE_CHECK` | `HTTP_HEALTH` | `0.8` | `15s` | `3s` | Target scrape availability (`up`) |

All 6 probes enforce `is_read_only=True` and `safety_class="SAFE_READ_ONLY"`.
