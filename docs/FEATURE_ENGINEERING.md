# AURA-Ops — Feature Engineering (`FEATURE_ENGINEERING.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/detection/feature_extractor.py`, `data_quality.py`, `baseline.py`

---

## 1. Verified Real Telemetry Features (Prometheus)

| Feature Key | Source / Derivation | Unit | Available Services | Notes |
| :--- | :--- | :---: | :--- | :--- |
| `process_cpu_usage` | `process_cpu_usage{job="mycinebook-services"}` | `ratio` (`0–1`) | All 7 Spring Boot services | JVM process CPU ratio |
| `jvm_heap_used_bytes` | `sum(jvm_memory_used_bytes{area="heap"})` | `bytes` | All 7 Spring Boot services | Heap RSS inside JVM |
| `jvm_threads_live` | `jvm_threads_live_threads` | `threads` | All 7 Spring Boot services | Live thread count |
| `http_request_rate` | `sum(rate(http_server_requests_seconds_count[1m]))` | `req/s` | All 7 Spring Boot services | Prometheus handles counter resets via `rate()` |
| `http_error_rate` | `sum(rate(...{outcome=~"CLIENT_ERROR\|SERVER_ERROR"}[1m]))` | `req/s` | All 7 Spring Boot services | 4xx + 5xx rate |
| `http_latency_p95` | `histogram_quantile(0.95, sum by (le) (rate(..._bucket[1m])))` | `s` | All 7 Spring Boot services | Empty buckets become `MISSING` (never `0`) |
| `http_error_ratio` | Derived: `http_error_rate / http_request_rate` | `ratio` | All 7 Spring Boot services | Zero-division guarded (omitted when `req_rate <= 0`) |
| `hikaricp_connections_active` | `hikaricp_connections_active` | `connections` | 5 DB-backed services | `auth`, `catalog`, `booking`, `payment`, `admin` |
| `hikaricp_connections_max` | `hikaricp_connections_max` | `connections` | 5 DB-backed services | Configured pool ceiling (`10`) |
| `db_pool_utilization` | Derived: `active / max` | `ratio` | 5 DB-backed services | Zero-division guarded |

**Explicitly Unavailable (No Exporter):**
- `frontend` (nginx) and `mysql-db` emit `exporter_availability` with `QualityStatus.MISSING` and are **never** converted to zeros or flagged as performance anomalies.

---

## 2. Data Quality States

| State | Trigger Condition | Downstream Effect |
| :--- | :--- | :--- |
| `VALID` | Finite numeric value within staleness window | Evaluated by detectors |
| `MISSING` | `None`, empty string, or absent exporter/target | Skipped; never triggers anomaly |
| `STALE` | `now_utc - observed_at > max_staleness_sec` (`180s`) | Skipped; distinguished from app failure |
| `INVALID` | `NaN`, `Inf`, or non-numeric string | Dropped & counted |
| `INSUFFICIENT_DATA` | Fewer than `min_samples` prior historical points | Skipped; warm-up reported explicitly |
