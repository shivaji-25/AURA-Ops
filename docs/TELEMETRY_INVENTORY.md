# AURA-Ops — Telemetry Source Inventory (`TELEMETRY_INVENTORY.md`)

> **Last Updated:** 2026-12-25 (Phase 12C-07 optional exporter profiles & actual schema review)  
> **Consumer:** AURA-Ops Phase 4 Backend Telemetry Adapters (`backend/app/adapters/`)  
> **Timezone / Clock Convention:** All containers run in **UTC** (`Z` ISO-8601 timestamps in Spring Boot logs, Prometheus Unix epoch UTC, Loki nanosecond Unix epoch UTC, and OTLP nanosecond spans). All containers share the local Docker Desktop / WSL2 kernel clock (`0` host clock skew).

---

## 1. Global Observability Endpoints

| Source | Protocol / API | Localhost Query Base URL | Docker Internal URL | Auth | Retention |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Prometheus** (`v2.54.1`) | HTTP PromQL API (`/api/v1/query`, `/query_range`, `/targets`) | `http://127.0.0.1:9090` | `http://prometheus:9090` | None (`127.0.0.1` only) | `3d` / `512MB` |
| **Loki** (`3.1.1`) | HTTP LogQL API (`/loki/api/v1/query`, `/query_range`, `/labels`) | `http://127.0.0.1:3100` | `http://loki:3100` | None (`127.0.0.1` only) | `72h` (`10m` compactor) |
| **Grafana Tempo** (`2.6.1`) | HTTP TraceQL API (`/api/search`, `/api/traces/{traceId}`) | `http://127.0.0.1:3200` | `http://tempo:3200` | None (`127.0.0.1` only) | `24h` (`5m` block) |
| **Grafana** (`11.2.2`) | Provisioned UI + `/api/ds/query` | `http://127.0.0.1:3000` | `http://grafana:3000` | Basic / Session (`observability/.env`) | Persistent volume |
| **Grafana Alloy** (`v1.5.1`) | Collector (`/-/ready`) | `http://127.0.0.1:12345` | `http://alloy:12345` | None (`127.0.0.1` only) | Push-only |
| **OTel Collector** (`0.114.0`) | OTLP (`4317` gRPC / `4318` HTTP) | *Not exposed on host* | `http://aura-otel-collector:4318` | Internal Docker net | `memory_limiter` 128 MiB |

---

## 2. Telemetry Correlation Strategy

- **Unified service naming:**
  - Prometheus label `service` matches Spring Boot `OTEL_SERVICE_NAME` and Alloy Docker compose label `service` (`api-gateway`, `auth-service`, `catalog-service`, `booking-service`, `payment-service`, `notification-service`, `admin-service`).
  - Trace → Log correlation: OTel Java Agent v2.11.0 populates Logback MDC keys `trace_id` (32-hex) and `span_id` (16-hex); `LOGGING_PATTERN_LEVEL` formats them into stdout; Grafana Alloy extracts `trace_id` and `span_id` into Loki `structured_metadata`.
  - Grafana cross-linking: `aura-loki` (`derivedFields`) extracts `trace_id=([0-9a-f]{32})` to jump to `aura-tempo`; `aura-tempo` (`tracesToLogsV2`) filters `aura-loki` by Trace ID (`[-1m, +1m]`).

---

## 3. Service-by-Service Telemetry Inventory

| Service | Telemetry Types | Metrics Scrape / Trace Service Name | Key Verified Metrics | Log Labels (`Loki`) | Trace Attributes (`Tempo`) | Known Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`api-gateway`** | Health, Metrics, Logs, Traces | `http://api-gateway:9091/actuator/prometheus` (15s)<br>`service.name=api-gateway` | `up`, `process_cpu_usage`, `jvm_memory_used_bytes`, `jvm_threads_live_threads`, `http_server_requests_seconds_*` (Netty) | `container`, `service`, `service_name`, `level`, `detected_level`, + structured `trace_id`, `span_id` | W3C HTTP client/server spans (`GET /api/*`), propagated `parentSpanId` | Zero custom `Logger` calls in business code; no HikariCP (stateless proxy) |
| **`auth-service`** | Health, Metrics, Logs, Traces | `http://auth-service:9091/actuator/prometheus` (15s)<br>`service.name=auth-service` | Above + `hikaricp_connections_active`, `hikaricp_connections_max`, `hikaricp_connections_pending` | Same as above (JWT/password/OTP/email redacted by Alloy) | HTTP server spans + JPA/Hibernate + MySQL `cinebook_auth.*` spans | `MailHealthIndicator` disabled (`MANAGEMENT_HEALTH_MAIL_ENABLED=false`) in dev |
| **`catalog-service`** | Health, Metrics, Logs, Traces | `http://catalog-service:9091/actuator/prometheus` (15s)<br>`service.name=catalog-service` | Above + HikariCP `cinebook_catalog` | Same as above | HTTP server/client (`-> booking-service`) + MySQL `cinebook_catalog.*` spans | None critical (Azure Blob calls are trace-captured if invoked) |
| **`booking-service`** | Health, Metrics, Logs, Traces | `http://booking-service:9091/actuator/prometheus` (15s)<br>`service.name=booking-service` | Above + HikariCP `cinebook_booking` | Same as above | HTTP server/client (`-> catalog-service`, `-> notification-service`) + MySQL spans | Scheduler logs lack parent HTTP trace unless traced independently |
| **`payment-service`** | Health, Metrics, Logs, Traces | `http://payment-service:9091/actuator/prometheus` (15s)<br>`service.name=payment-service` | Above + HikariCP `cinebook_payment` | Same as above (Razorpay `keySecret` & Bearer tokens redacted) | HTTP server/client (`-> booking-service`, Razorpay) + MySQL spans | Offline payment flows fail gracefully (`BASELINE_KNOWN`) |
| **`notification-service`** | Health, Metrics, Logs, Traces | `http://notification-service:9091/actuator/prometheus` (15s)<br>`service.name=notification-service` | `up`, `process_cpu_usage`, `jvm_*`, `http_server_requests_seconds_*` | Same as above (SMTP/email PII redacted) | HTTP server spans (`/api/notifications/*`) | Internal-only (`8085` not on host); no DB pool; `MailHealthIndicator` disabled in dev |
| **`admin-service`** | Health, Metrics, Logs, Traces | `http://admin-service:9091/actuator/prometheus` (15s)<br>`service.name=admin-service` | Above + HikariCP `cinebook_admin` | Same as above | 5-service fan-out traces (`-> auth`, `-> catalog`, `-> booking`) + MySQL spans | Zero custom `Logger` calls; cold first `/api/admin/dashboard` hit can timeout `api-gateway` (15s) |
| **`cinebook-frontend`** | Logs (Docker stdout) | *Optional profile:* `nginx-exporter` (`observability/exporters/nginx-status.conf`, port `8089` internal; NOT running by default) | *Unsupported gap unless `exporters` profile enabled* (kept `UNKNOWN` on dashboard) | `container="cinebook-frontend"`, `service="frontend"`, `service_name="frontend"` | *Unsupported gap* (browser SPA RUM not deployed) | Stock Nginx `default.conf` lacks `stub_status`; enable read-only mount + `--profile exporters` (~32 MiB cap) |
| **`cinebook-mysql`** | Logs (Docker stdout), Health (`docker ps`) | *Optional profile:* `mysqld-exporter` (`observability/compose.observability.yml`, `mem_limit: 64m`, NOT running by default) | *Unsupported gap unless `exporters` profile enabled* (DB pool metrics via HikariCP; kept `UNKNOWN` on dashboard) | `container="cinebook-mysql"`, `service="mysql-db"`, `service_name="mysql-db"` | *Captured on client side* (`SELECT`/`INSERT`/`ALTER` JDBC spans inside services) | Needs dedicated `PROCESS`/`REPLICATION CLIENT` exporter account via `observability/.env.exporters`; never reuses `root` or `aura_ops_app` |

---

## 4. Phase 4 Ingestion Contract Summary

1. **Bounded PromQL templates:** Phase 4 adapters must parameterize only the approved queries in `docs/OBSERVABILITY.md` §6 (`service` validated against the 7 known identifiers — never execute arbitrary PromQL strings or add unbounded labels like `user_id` or `booking_id`).
2. **Missing telemetry semantics:** Because `metrics`, `logging`, and `tracing` run via optional Compose profiles, Phase 4 normalization must treat HTTP connection errors or empty profile results as `MISSING` / `UNAVAILABLE` evidence rather than `0.0` metric values or service failure.
3. **Trace-to-Incident enrichment:** Phase 4 can correlate Prometheus latency/error spikes with Loki `trace_id` structured metadata and query `/api/traces/{traceId}` from `http://127.0.0.1:3200`.
