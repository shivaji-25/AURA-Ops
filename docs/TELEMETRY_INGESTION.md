# AURA-Ops — Telemetry Ingestion & Normalization (`TELEMETRY_INGESTION.md`)

> **Last Updated:** 2026-12-24  
> **Scope:** Phase 4 independent HTTPX adapters (`backend/app/adapters/`) and unified normalizer (`backend/app/normalization/`).

---

## 1. Adapter Architecture & Resilience

Every adapter uses `HttpTelemetryClient` (`backend/app/adapters/http_base.py`) configured via `TELEMETRY_TIMEOUT_SEC` (default `5.0s`) and `TELEMETRY_MAX_RETRIES` (default `1`), mapping timeouts/network/5xx errors to `AdapterUnavailableError` and invalid/rejected requests to `AdapterQueryError`.

- **No arbitrary query execution:** Prometheus accepts only allowlisted template keys (`METRIC_TEMPLATES`); Loki validates `service`, `severity`, and 32-hex `trace_id`; Tempo validates `service` and hex `trace_id`.
- **Direct Tempo queries:** Distributed traces are queried directly from Tempo (`http://127.0.0.1:3200`), never from OTel Collector.
- **Tempo 2.6 readiness fallback:** `TempoAdapter.health_check()` checks `/ready` and falls back to `/api/search?limit=1` because Tempo 2.6 single-binary `/ready` can transiently return `503` while the ingester ring waits 15s even when traces are queryable.

---

## 2. Verified Allowlisted Prometheus Templates (`METRIC_TEMPLATES`)

| Template Key | Unit | Description |
| :--- | :--- | :--- |
| `service_up` | `state` | Prometheus scrape availability (`1`=UP, `0`=DOWN) |
| `http_requests_total` | `count` | Cumulative `http_server_requests_seconds_count` |
| `http_request_rate` | `req/s` | 1m throughput rate |
| `http_error_rate` | `req/s` | 1m `CLIENT_ERROR\|SERVER_ERROR` rate |
| `http_latency_p95` | `s` | 1m p95 latency from `http_server_requests_seconds_bucket` |
| `jvm_heap_used_bytes` | `bytes` | JVM heap used (`area="heap"`) |
| `process_cpu_usage` | `ratio` | Process CPU ratio (`0.0–1.0`) |
| `jvm_threads_live` | `threads` | Live JVM thread count |
| `hikaricp_connections_active` | `connections` | Active HikariCP pool connections |
| `hikaricp_connections_max` | `connections` | Maximum HikariCP pool size |

*(Allowed services: the 7 instrumented Spring Boot microservices. `frontend` and `mysql-db` have no Prometheus exporter and remain `UNKNOWN` in `services`.)*

---

## 3. Unified `NormalizedSignal` Schema & Missing-Data Semantics

- **Fields:** `service_name`, `telemetry_type` (`METRIC`/`LOG`/`TRACE`), `source` (`PROMETHEUS`/`LOKI`/`TEMPO`), `observed_at` (UTC), `collected_at` (UTC), `metric_name`, `metric_value`, `unit`, `severity`, `trace_id`, `span_id`, `correlation_id`, `external_ref`, `summary_redacted`, `payload_hash` (SHA-256), `data_quality_status`, `is_available`.
- **Missing telemetry rule:** `None`, `""`, `NaN`, and `Inf` **always** map to `metric_value=None`, `is_available=False`, and `data_quality_status="MISSING"|"UNAVAILABLE"|"INVALID"` — **never `0`**.
- **Privacy & storage hygiene:** All log lines and summaries pass through `redact_text(...)` before serialization or persistence in MySQL `evidence_references`. Raw telemetry payloads remain exclusively in Prometheus, Loki, and Tempo.
