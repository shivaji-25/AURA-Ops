# AURA-Ops — Performance & Resource Evaluation (`PERFORMANCE_REPORT.md`)

> **Date:** `2026-12-26` | **Host:** Windows 11, `15.69 GB` physical RAM (**`0.83 GB` free** at snapshot), `12` logical CPUs, Docker ceiling `7.602 GiB`.

## 1. Live Process & Container Footprint (`15/15` Running)

| Component | CPU % | Memory RSS | Notes |
| :--- | :---: | :---: | :--- |
| `cinebook-mysql` | `0.90%` | `488.1 MiB` | `healthy`, port `3307` |
| `cinebook-catalog-service` | `0.25%` | `431.8 MiB` | Java 21 + OTel Agent |
| `cinebook-booking-service` | `0.30%` | `411.2 MiB` | Java 21 + OTel Agent |
| `cinebook-admin-service` | `0.19%` | `403.9 MiB` | Java 21 + OTel Agent |
| `cinebook-payment-service` | `0.30%` | `398.3 MiB` | Java 21 + OTel Agent |
| `cinebook-auth-service` | `0.29%` | `350.1 MiB` | Java 21 + OTel Agent |
| `cinebook-api-gateway` | `0.13%` | `333.5 MiB` | Spring Cloud Gateway |
| `aura-tempo` | `0.06%` | `284.9 MiB` | Trace storage (`24h`) |
| `cinebook-notification-service` | `0.17%` | `272.4 MiB` | Internal-only (`8085`) |
| `aura-loki` | `0.63%` | `92.84 MiB` | Log storage (`72h`) |
| `aura-alloy` | `0.56%` | `63.45 MiB` | Log collector + redaction |
| `aura-prometheus` | `0.00%` | `61.77 MiB` | `8/8` targets (`15s` scrape) |
| `aura-grafana` | `0.10%` | `61.16 MiB` | Provisioned dashboards |
| `aura-otel-collector` | `0.43%` | `38.00 MiB` | Internal `4317`/`4318` |
| `cinebook-frontend` | `0.00%` | `11.77 MiB` | Nginx static SPA |
| **Total Docker (`15` containers)** | — | **`3,703.2 MiB` (~`3.62 GiB`)** | Within `7.602 GiB` cap |
| **FastAPI backend (`PID 1232`)** | `34.23s` CPU | **`139.8 MB` WS** | Native Python `3.14.3` |

## 2. Measured Latencies
- `GET /health/live`: **`182.10 ms`** (`HTTP 200`)
- `GET /health` (MySQL + Prom + Loki + Tempo): **`1,970.02 ms`** (`HTTP 200`)
- MySQL `aura_ops` metadata + 18-table `COUNT(*)`: **`361.79 ms`**
- `F01` catalog baseline (`24` steady GETs): `mean=25.55 ms`, `p95=32.36 ms`, `3.623 req/s`, `0` errors
- Phase 12D detection latency (`replay`): `8.73–14.73 ms` (`F01` live: `48.60 ms`)
- Phase 12D RCA latency (`ranker-v1.1` + `ranker-v1.0`): `49.10–91.33 ms`
- Active diagnostic probe execution (`replay`): `0.51–1.70 ms`
- Remediation simulation verification: `0.012 ms`
- Frontend Vite production build: `2,874` modules, `624.11 kB` JS (`184.16 kB` gzip) in `18.56s`

## 3. Bottlenecks
- Host free RAM (`0.65–0.83 GB`) is the primary bottleneck — optional exporters (`mysqld-exporter`, `nginx-exporter`) and duplicate isolated Compose stacks remain stopped.
- Main frontend bundle (`624.11 kB`) triggers Vite's >500 kB warning (route-based code splitting recommended).
