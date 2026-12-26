# AURA-Ops — Local Deployment Guide (`DEPLOYMENT.md`)

> **Last Updated:** 2026-12-24  
> **Scope:** Verified Phase 2 (`MyCineBook/` via Docker) + Phase 3 (`observability/` staged profiles) local deployment.

---

## 1. Verified Host Environment

- **OS:** Windows 11 (`amd64`), WSL2 enabled
- **CPU / RAM:** 12 logical processors, **~15.69 GB** host RAM (`7.602 GiB` allocated to Docker Desktop/WSL2)
- **Tools:** Docker `29.6.1`, Docker Compose `v5.3.0`, Git `2.53.0.windows.2`, Python `3.14.3` (`pip 26.3.1` inside `.venv`), Node `v24.14.0`, JDK `25.0.2`, Maven `3.9.9`

---

## 2. Running `MyCineBook` (Docker Compose `mycinebook` Project)

All 7 Spring Boot fat JARs (Java-21 bytecode) reside in `.build/jars/*.jar`, built offline via host Maven using `.build/Dockerfile.runtime` (`eclipse-temurin:21-jre-alpine`). `docker-compose.cinebook.override.yml` applies non-invasive runtime overrides:
- Remaps MySQL host port to `3307:3306` (`--innodb-buffer-pool-size=128M`) to avoid local `mysqld` on `3306`.
- Publishes **no host port** for `notification-service` (`ports: !override []` — `8085/tcp` remains internal-only).
- Exposes **only** `/actuator/health` and `/actuator/prometheus` on internal port `9091` (never published to Windows host).
- Mounts `.build/otel/opentelemetry-javaagent.jar` (`v2.11.0`, `:ro`) and caps JVM heaps (`-Xms64m -Xmx320m`; `-Xmx256m` for `notification-service`).

```powershell
# Tier 1: MySQL 8.0 (wait until healthy)
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d --wait mysql-db

# Tier 2 & 3: All 7 Spring Boot services + React frontend
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d --build auth-service catalog-service booking-service payment-service notification-service admin-service api-gateway frontend

# Safe stop / restart (NEVER use down -v — preserves mycinebook_db_data)
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml stop
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d
```

---

## 3. Running the Observability Stack (Staged Profiles)

Prerequisite: Create `observability/.env` from `observability/.env.example` with local Grafana admin credentials (`GF_SECURITY_ADMIN_USER`, `GF_SECURITY_ADMIN_PASSWORD`).

```powershell
# Stage A: Metrics & Dashboards (Prometheus + Grafana)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics up -d

# Stage B: + Log Aggregation (Loki + Grafana Alloy)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging up -d

# Stage C: + Distributed Tracing (OTel Collector + Grafana Tempo)
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging --profile tracing up -d
```

---

## 4. Verified Service URLs, Ports & Staged Resource Measurements

### 4.1 Exposed vs. Internal Network Surface

| Container | Host Port → Container Port | Scope | Verified URL |
| :--- | :--- | :--- | :--- |
| `cinebook-frontend` | `0.0.0.0:80 → 80` | Host Local | `http://localhost:80` |
| `cinebook-api-gateway` | `0.0.0.0:8080 → 8080` (`9091` internal) | Host / Internal | `http://localhost:8080` |
| `cinebook-auth-service` | `0.0.0.0:8081 → 8081` (`9091` internal) | Host / Internal | `http://localhost:8081` |
| `cinebook-catalog-service` | `0.0.0.0:8082 → 8082` (`9091` internal) | Host / Internal | `http://localhost:8082` |
| `cinebook-booking-service` | `0.0.0.0:8083 → 8083` (`9091` internal) | Host / Internal | `http://localhost:8083` |
| `cinebook-payment-service` | `0.0.0.0:8084 → 8084` (`9091` internal) | Host / Internal | `http://localhost:8084` |
| `cinebook-notification-service` | *None* (`8085/tcp`, `9091/tcp` internal) | **Internal Only** | `http://notification-service:8085` (Docker net) |
| `cinebook-admin-service` | `0.0.0.0:8086 → 8086` (`9091` internal) | Host / Internal | `http://localhost:8086` |
| `cinebook-mysql` | `0.0.0.0:3307 → 3306` | Host Local | `127.0.0.1:3307` |
| `aura-prometheus` (`v2.54.1`) | `127.0.0.1:9090 → 9090` | Loopback Only | `http://127.0.0.1:9090` |
| `aura-grafana` (`11.2.2`) | `127.0.0.1:3000 → 3000` | Loopback Only | `http://127.0.0.1:3000` |
| `aura-loki` (`3.1.1`) | `127.0.0.1:3100 → 3100` | Loopback Only | `http://127.0.0.1:3100` |
| `aura-alloy` (`v1.5.1`) | `127.0.0.1:12345 → 12345` | Loopback Only | `http://127.0.0.1:12345` |
| `aura-tempo` (`2.6.1`) | `127.0.0.1:3200 → 3200` | Loopback Only | `http://127.0.0.1:3200` |
| `aura-otel-collector` (`0.114.0`) | *None* (`4317/tcp`, `4318/tcp` internal) | **Internal Only** | `http://aura-otel-collector:4318` (Docker net) |

### 4.2 Verified Memory Progression Across Staged Profiles (`docker stats --no-stream`)

| Stage | Description | Total CineBook RAM | Total Observability RAM | Combined RAM (`% of 7.602 GiB WSL2`) |
| :---: | :--- | :---: | :---: | :---: |
| **Stage 1** | CineBook baseline (no Actuator/OTel/observability) | `~2,007.2 MiB` | `0 MiB` | **`~2,007.2 MiB`** (~1.96 GiB / `25.8%`) |
| **Stage 2** | + Actuator `:9091` + Prometheus (`v2.54.1`) | `~2,338.1 MiB` | `26.56 MiB` | **`~2,364.7 MiB`** (~2.31 GiB / `30.4%`) |
| **Stage 3** | + Grafana (`11.2.2`) | `~2,361.4 MiB` | `91.78 MiB` | **`~2,453.2 MiB`** (~2.40 GiB / `31.5%`) |
| **Stage 4** | + Loki (`3.1.1`) + Grafana Alloy (`v1.5.1`) | `~2,383.8 MiB` | `193.01 MiB` | **`~2,576.8 MiB`** (~2.52 GiB / `33.1%`) |
| **Stage 5** | + OTel Java Agent (`v2.11.0`) + OTel Collector (`0.114.0`) + Tempo (`2.6.1`) *(Steady Post-Boot)* | `~2,680.9 MiB` | `329.73 MiB` | **`~3,010.6 MiB`** (~2.94 GiB / `38.7%`) |

Docker disk usage at Stage 5 (`docker system df`): Images `5.123 GB` (15 active / 18 total), Containers `917.5 kB`, Local Volumes `215.5 MB` (5 volumes including `mycinebook_db_data`), Build Cache `2.974 GB`.

---

## 5. AURA-Ops FastAPI Backend (`backend/` — Phase 4)

```powershell
# Activate isolated Python 3.14.3 environment (Windows PowerShell)
.\backend\.venv\Scripts\Activate.ps1

# Copy env template and populate local secrets (DATABASE_URL for aura_ops_app, AURA_JWT_SECRET >=32 chars)
# Apply Alembic migrations using transient DDL credentials:
#   $env:ALEMBIC_DATABASE_URL="mysql+pymysql://root:<pw>@127.0.0.1:3307/aura_ops?charset=utf8mb4"
#   .\backend\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head

# Start FastAPI backend bound to loopback only (Swagger UI: http://127.0.0.1:8000/docs)
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Run complete unit + live integration + observability test suite
.\backend\.venv\Scripts\python.exe -m pytest tests -v
```

*(Note: Phase 5 Anomaly Detection, Phase 6 RCA, and Phase 7+ dashboard/UI are **not yet implemented**; controlled fault injection is deferred to **Phase 11**.)*
