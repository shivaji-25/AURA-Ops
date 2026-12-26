# AURA-Ops — Observability Integration Guide (`OBSERVABILITY.md`)

> **Last Updated:** 2026-12-24  
> **Phase:** Phase 3 — Complete and Verified  
> **Target System:** `MyCineBook/` (9 containers on Docker network `mycinebook_default`)

---

## 1. Architecture Overview

The Phase 3 observability stack runs in logically separated containers under `observability/compose.observability.yml` using **staged Docker Compose profiles** (`metrics`, `logging`, `tracing`) attached to `mycinebook_default`. All UI/query endpoints bind exclusively to `127.0.0.1`, while OTLP ingestion (`4317`/`4318`) and Spring Boot Actuator (`9091`) remain internal to `mycinebook_default`.

```mermaid
flowchart TB
    subgraph CineBook["MyCineBook Containers (mycinebook_default)"]
        FE["cinebook-frontend (nginx :80)"]
        GW["api-gateway (:8080 / internal :9091)"]
        SVCS["6 Spring Boot Services (internal :9091 Actuator)"]
        NOTIF["notification-service (:8085 internal-only)"]
        MY[("cinebook-mysql (3307->3306)")]
    end

    subgraph ObsMetrics["Profile: metrics"]
        PROM["aura-prometheus v2.54.1 (127.0.0.1:9090)"]
        GRAF["aura-grafana 11.2.2 (127.0.0.1:3000)"]
    end

    subgraph ObsLogging["Profile: logging"]
        ALLOY["aura-alloy v1.5.1 (127.0.0.1:12345)"]
        LOKI["aura-loki 3.1.1 (127.0.0.1:3100)"]
    end

    subgraph ObsTracing["Profile: tracing"]
        OTEL["aura-otel-collector 0.114.0 (internal :4317/:4318)"]
        TEMPO["aura-tempo 2.6.1 (127.0.0.1:3200)"]
    end

    GW & SVCS & NOTIF -->|"/actuator/prometheus (:9091, 15s)"| PROM
    GW & SVCS & NOTIF -->|"stdout JSON-file -> Docker socket + redaction"| ALLOY -->|"Push HTTP"| LOKI
    FE & MY -->|"Docker stdout logs"| ALLOY
    GW & SVCS & NOTIF -->|"OTLP HTTP/protobuf (:4318) w/ OTel Java Agent v2.11.0"| OTEL -->|"OTLP gRPC (:4317)"| TEMPO
    PROM -->|"PromQL"| GRAF
    LOKI -->|"LogQL + derivedFields(trace_id)"| GRAF
    TEMPO -->|"TraceQL + tracesToLogsV2"| GRAF
```

---

## 2. Pinned Component Versions & Configuration Files

| Component | Image / Artifact | Version | Profile | Host Binding | Config File |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Prometheus** | `prom/prometheus` | `v2.54.1` | `metrics` | `127.0.0.1:9090` | `observability/prometheus/prometheus.yml`, `alerts.yml` |
| **Grafana** | `grafana/grafana` | `11.2.2` | `metrics` | `127.0.0.1:3000` | `observability/grafana/provisioning/`, `dashboards/cinebook-observability.json` |
| **Loki** | `grafana/loki` | `3.1.1` | `logging` | `127.0.0.1:3100` | `observability/loki/loki-config.yml` |
| **Grafana Alloy** | `grafana/alloy` | `v1.5.1` | `logging` | `127.0.0.1:12345` | `observability/log-collector/config.alloy` |
| **OpenTelemetry Collector** | `otel/opentelemetry-collector-contrib` | `0.114.0` | `tracing` | Internal only (`4317`/`4318`) | `observability/opentelemetry/otel-collector-config.yaml` |
| **Grafana Tempo** | `grafana/tempo` | `2.6.1` | `tracing` | `127.0.0.1:3200` | `observability/tracing/tempo.yaml` |
| **OTel Java Agent** | `opentelemetry-javaagent.jar` | `2.11.0` | `MyCineBook` runtime | Mounted `:ro` at `/otel/` | `docker-compose.cinebook.override.yml` |

---

## 3. Minimal Non-Business-Logic Instrumentation Applied (Option A)

1. **`MyCineBook/*/pom.xml` (7 files):** Added `spring-boot-starter-actuator` and `micrometer-registry-prometheus` (matching Spring Boot `3.3.5` BOM). Zero controllers, entities, DTOs, services, or SQL schemas were changed.
2. **`SecurityConfig.java` (`auth`, `catalog`, `booking`, `payment`, `admin`):** Permitted `"/actuator/health"` and `"/actuator/prometheus"` (required so Prometheus can scrape `:9091` without customer JWTs).
3. **Management isolation (`docker-compose.cinebook.override.yml`):**
   - `MANAGEMENT_SERVER_PORT=9091` (unpublished to Windows host).
   - `MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE=health,prometheus` (`/actuator/env`, `/beans`, `/heapdump` remain `404`).
   - `MANAGEMENT_ENDPOINT_HEALTH_SHOW_DETAILS=never`.
   - `SPRING_APPLICATION_JSON={"management":{"metrics":{"distribution":{"percentiles-histogram":{"http.server.requests":true}}}}}` (enables `http_server_requests_seconds_bucket` for p95 latency).
   - `MANAGEMENT_HEALTH_MAIL_ENABLED=false` on `auth-service` and `notification-service` (prevents `MailHealthIndicator` from marking `/actuator/health` `DOWN` when local dev `MAIL_USERNAME` is empty; `MAIL_DEV_MODE=true` is used locally).
4. **OpenTelemetry Java Agent v2.11.0 (`docker-compose.cinebook.override.yml`):**
   - `JAVA_TOOL_OPTIONS=-javaagent:/otel/opentelemetry-javaagent.jar -Xms64m -Xmx320m` (`-Xmx256m` on `notification-service`).
   - `OTEL_TRACES_EXPORTER=otlp`, `OTEL_METRICS_EXPORTER=none`, `OTEL_LOGS_EXPORTER=none` (avoids duplicating Prometheus/Alloy).
   - `OTEL_PROPAGATORS=tracecontext,baggage` (W3C Trace Context across Gateway `WebClient` and backend `RestClient`).
   - `OTEL_TRACES_SAMPLER=parentbased_traceidratio`, `OTEL_TRACES_SAMPLER_ARG=1.0` (100% deterministic capture for low-volume local research; tunable via override).
   - `OTEL_INSTRUMENTATION_LOGBACK_MDC_ENABLED=true` with `LOGGING_PATTERN_LEVEL=%5p [trace_id=%X{trace_id:-} span_id=%X{span_id:-}]`.

---

## 4. Security & Privacy Controls

- **Localhost-only bindings:** Prometheus (`127.0.0.1:9090`), Grafana (`127.0.0.1:3000`), Loki (`127.0.0.1:3100`), Alloy (`127.0.0.1:12345`), and Tempo (`127.0.0.1:3200`).
- **Credentials externalized:** Grafana admin credentials loaded from gitignored `observability/.env` (`GF_USERS_ALLOW_SIGN_UP=false`, `GF_AUTH_ANONYMOUS_ENABLED=false`).
- **Internal-only endpoints:** `notification-service:8085`, all `:9091` Actuator listeners, and `otel-collector:4317/4318` are unreachable from `127.0.0.1`.
- **Log PII/secret redaction (`observability/log-collector/config.alloy`):** `stage.replace` scrubs Bearer JWTs (`[REDACTED_JWT]`), `X-Internal-Api-Key` (`[REDACTED_API_KEY]`), password/OTP/token key-values (`[REDACTED]`), and email local-parts (`[REDACTED_EMAIL]@domain`) *before* `loki.write`.

---

## 5. Startup & Shutdown Commands (Staged Profiles)

```powershell
# Metrics profile (Prometheus + Grafana)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics up -d

# Logging profile (+ Loki + Grafana Alloy)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging up -d

# Full Phase 3 stack (+ OpenTelemetry Collector + Tempo)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging --profile tracing up -d

# Stop observability stack without deleting CineBook containers or volumes
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging --profile tracing stop
```

---

## 6. Verified Query Reference

### PromQL
- Availability: `up{job="mycinebook-services"}`
- Request throughput (req/s): `sum by (service) (rate(http_server_requests_seconds_count{job="mycinebook-services"}[1m]))`
- p95 latency (seconds): `histogram_quantile(0.95, sum by (le, service) (rate(http_server_requests_seconds_bucket{job="mycinebook-services"}[1m])))`
- 4xx/5xx error rate: `sum by (service, status) (rate(http_server_requests_seconds_count{job="mycinebook-services", outcome=~"CLIENT_ERROR|SERVER_ERROR"}[1m]))`
- Process CPU (%): `process_cpu_usage{job="mycinebook-services"} * 100`
- JVM heap used (bytes): `sum by (service) (jvm_memory_used_bytes{job="mycinebook-services", area="heap"})`
- HikariCP connections: `hikaricp_connections_active{job="mycinebook-services"}` and `hikaricp_connections_max{job="mycinebook-services"}`

### LogQL
- All CineBook service logs: `{container=~"cinebook-.*"}`
- Warnings/Errors by service: `{service=~".+", level=~"WARN|ERROR"}`
- Logs correlated to traces: `{container=~"cinebook-.*"} |= "trace_id="`

### TraceQL / Tempo HTTP
- Search traces by service: `GET http://127.0.0.1:3200/api/search?q={resource.service.name="admin-service"}`
- Fetch full OTLP trace JSON: `GET http://127.0.0.1:3200/api/traces/<traceId>`

---

## 7. Known Instrumentation Gaps & Limitations

1. **`cinebook-mysql` & `cinebook-frontend` (nginx):** Not Spring Boot — expose Docker logs to Loki (`frontend` / `mysql-db` service labels), but have no Prometheus exporter (`mysqld_exporter` / `nginx_exporter` omitted to conserve WSL2 memory) and emit no OTel spans.
2. **MySQL DB query latency (`jvm` / `jdbc` metrics):** Spring Boot JDBC auto-metrics are not bound into `http_server_requests_*`; HikariCP pool usage (`hikaricp_connections_active`, `acquire`, `usage`) and Hibernate/JDBC trace spans in Tempo provide DB visibility instead.
3. **Sparse application-level `Logger` statements in `api-gateway` and `admin-service`:** Spring framework logs (`DispatcherServlet`) emit `trace_id`/`span_id` into Loki, whereas custom business `Logger` calls are concentrated in `auth`, `booking`, and `payment`.
4. **Actuator mail check disabled in dev:** `MANAGEMENT_HEALTH_MAIL_ENABLED=false` on `auth-service` and `notification-service` due to blank SMTP credentials in local dev.
5. **Pre-existing `MyCineBook` baseline defects (`BASELINE_KNOWN`):** Left intentionally untouched (`NotificationClient` missing `X-Internal-Api-Key`, `BookingServiceClient` count field mismatch, `PaymentService` rollback on failure, zero `RestClient` timeouts, cold-hit `admin/dashboard` `504`).
