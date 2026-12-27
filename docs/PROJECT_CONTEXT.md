# AURA-Ops — Project Context

> **Research Title:** *AURA-Ops — Active Uncertainty-Guided Root-Cause Analysis and Verified Remediation in Self-Healing Cloud Applications*  
> **Phase:** Phases 0–12F Complete + Phase 13 Core Recovery Workflow `[0.13.0]` (`SIMULATION_ONLY`; migration `0009` & real recovery approval pending)  
> **Target System:** `MyCineBook/` (existing movie ticket booking microservices application)  
> **Last Updated:** 2026-12-27  
> **Note:** Latest verified backend/API/audit-lock state is tracked in [BACKEND_COMPLETE_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/BACKEND_COMPLETE_AUDIT.md) and [COMPLETE_REAL_DATA_INTEGRATION_REPORT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/COMPLETE_REAL_DATA_INTEGRATION_REPORT.md).
> **Repository Baseline:** GitHub `origin/main` at commit `bc5a4e9` (`MyCineBook` linked via `.gitmodules`); local 4-page PDF report `docs/AURA-Ops_Project_Completion_Report_Phase_0_to_12C.pdf`

---

## 1. Purpose of This Document

This document establishes the shared engineering and research context for **AURA-Ops** before any instrumentation, observability stack deployment, backend/frontend development, or fault-injection experiments begin. Every statement about `MyCineBook/` is grounded in direct inspection of source code and configuration files. No `.env` secret values were read or recorded, and no `MyCineBook/` files were modified.

---

## 2. Target System Overview (`MyCineBook`)

`MyCineBook/` is a full-stack movie ticket booking platform migrated into a Spring Boot + React microservices architecture:

- **7 Spring Boot `3.3.5` (Java `21`) services:** `api-gateway`, `auth-service`, `catalog-service`, `booking-service`, `payment-service`, `notification-service`, `admin-service`
- **1 React `19` / Vite `6` SPA frontend:** `cinebook-frontend`
- **1 shared MySQL `8.0` server** hosting **5 logical databases** (database-per-service naming via environment variables: `AUTH_DB_NAME`, `CATALOG_DB_NAME`, `BOOKING_DB_NAME`, `PAYMENT_DB_NAME`, `ADMIN_DB_NAME`)
- **External integrations:** Gmail SMTP (`smtp.gmail.com:587`), Razorpay REST API (`https://api.razorpay.com/v1`), Azure Blob Storage (`azure-storage-blob:12.25.1` for movie posters)
- **Cloud deployment target (from CI):** Azure Container Apps (`student-microservices-rg`), images pushed to GitHub Container Registry (`ghcr.io`) via `MyCineBook/.github/workflows/deploy.yml`

---

## 3. Why `MyCineBook` Is Suitable for AURA-Ops Research

Direct code inspection reveals characteristics that make `MyCineBook` a realistic cloud-native testbed for **Active Uncertainty-Guided RCA and Verified Remediation**:

1. **Multi-hop synchronous dependency chains:** User checkout traverses `cinebook-frontend` → `api-gateway` → `payment-service` → `booking-service` → `catalog-service` and `booking-service` → `notification-service`, plus external Razorpay and Gmail SMTP dependencies.
2. **Real, unmitigated resilience flaws:** Zero HTTP client timeouts across all `RestClient` beans, no retries/circuit breakers, outbound HTTP calls inside `@Transactional` database transactions, and silent exception swallowing in multiple services.
3. **Rich domain invariants:** Composite-PK seat locking (`seat_lock`), server-side price derivation, HMAC payment signature verification, auto-refund logic, showtime overlap prevention, and 2-hour cancellation rules.
4. **Severe observability blind spots:** Zero Actuator endpoints active in runtime, zero Micrometer/Prometheus metrics, zero distributed tracing/correlation IDs, and minimal/absent logging in several services — providing a clean baseline to quantify the impact of observability and active diagnostic probing.
5. **Pre-existing latent bugs:** Useful both as remediation validation targets and to avoid confusing baseline defects with injected faults during evaluation (detailed in `docs/EXISTING_SYSTEM_ANALYSIS.md`).

---

## 4. Local Environment Inspection (Verified vs Prompt Assumptions)

### 4.1 Observed Host Machine (Verified via read-only CLI checks)

| Tool / Spec | Observed Value | Evidence / Implication |
| :--- | :--- | :--- |
| OS | Windows 11 (`10.0`, `amd64`) | Matches prompt baseline |
| CPU | **12 logical processors** (`docker info`: `12 CPUs`) | Confirmed |
| Physical RAM | `16,849,293,312` bytes (~**15.69 GB** / ~16 GB) | Host has ~16 GB RAM (WSL2 / Docker Desktop currently allocates `8,162,787,328` bytes ≈ **7.60 GB**) |
| WSL2 | Enabled (Docker Desktop backend) | Verified via user report & `docker info` |
| Python | **`3.14.3`** | Confirmed |
| Java (`java -version`) | **JDK `25.0.2`** (`Oracle Corporation`) | **Version mismatch:** All 7 `pom.xml` files declare `<java.version>21</java.version>` and Dockerfiles use `eclipse-temurin:21`. Docker builds avoid host JDK 25! |
| Maven (`mvn -version`) | Apache Maven `3.9.9` (running on JDK `25.0.2`) | Present; warns on restricted native access (`JansiLoader`) |
| Node.js / npm | Node **`v24.14.0`**, npm `11.11.1` | Present (`cinebook-frontend/Dockerfile` uses `node:20-alpine`) |
| Docker (`docker --version`) | **Docker `29.6.1`** (`build 8900f1d`), **Docker Compose `v5.3.0`** | Daemon running, verified via `docker info` & user's `hello-world` test |
| MySQL CLI (`mysql --version`) | **Not found in `PATH`** | However, local `mysqld` (PID `5852`) **is** listening on host port **`3306`** |
| Pre-built artifacts | `MyCineBook/*/target/*.jar`: **none found**; `MyCineBook/cinebook-frontend/node_modules`: **present (`True`)** | Backend JARs are not currently packaged |
| Automated tests | `*Test*.java` inside `MyCineBook/`: **0 files** | No unit/integration test suite exists in the target system |

### 4.2 Existing `.env` Configuration Keys (Values Redacted)

`MyCineBook/.env` exists (and is gitignored by `MyCineBook/.gitignore`). Only **key names** were inspected:

- Ports: `GATEWAY_PORT`, `AUTH_SERVICE_PORT`, `CATALOG_SERVICE_PORT`, `BOOKING_SERVICE_PORT`, `PAYMENT_SERVICE_PORT`, `NOTIFICATION_SERVICE_PORT`, `ADMIN_SERVICE_PORT`
- Service URLs: `AUTH_SERVICE_URL`, `CATALOG_SERVICE_URL`, `BOOKING_SERVICE_URL`, `PAYMENT_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`, `ADMIN_SERVICE_URL`
- CORS: `CORS_ALLOWED_ORIGINS`
- Database: `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_POOL_SIZE`, `AUTH_DB_NAME`, `CATALOG_DB_NAME`, `BOOKING_DB_NAME`, `PAYMENT_DB_NAME`, `ADMIN_DB_NAME`
- Security & Auth: `JWT_SECRET`, `JWT_ACCESS_EXPIRY_MS`, `JWT_REFRESH_EXPIRY_MS`, `INTERNAL_API_KEY`, `ENCRYPTION_MASTER_KEY`, `APP_SEED_ADMIN_EMAIL`, `APP_SEED_ADMIN_PASSWORD`
- Mail: `MAIL_DEV_MODE`

**Notable missing keys compared to `MyCineBook/docker-compose.yml`:** `MAIL_USERNAME`, `MAIL_PASSWORD`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CONTAINER_NAME`, `AZURE_CDN_DOMAIN`, `UPLOADS_DIR`, `PUBLIC_BASE_URL` are not present in `.env` (most have empty/default fallbacks in `application.yml`). Note that `MAIL_DEV_MODE` enables OTP return in API responses when `true`.

---

## 5. Required Tools & Exact Commands to Run `MyCineBook` Locally

> **Important:** Per Phase 0 strict rules, **none** of these commands have been executed and no dependencies were installed.

### 5.1 Required Tools (Native / No-Docker Path)

1. **JDK 21** (recommended over installed JDK 25 to match `<java.version>21</java.version>` in all `pom.xml` files)
2. **Apache Maven 3.9+** (`3.9.9` already installed)
3. **MySQL 8.0 Server** (reachable at `${DB_HOST}:${DB_PORT}` with TLS enabled — **important:** all 5 JDBC URLs enforce `useSSL=true&requireSSL=true&verifyServerCertificate=false`, so a local MySQL instance must support SSL, or the connection string/profile will need adjustment later)
4. **Node.js 20+** and **npm** (`v24.14.0` / `11.11.1` already installed)
5. *(Optional for full feature parity)*: Gmail SMTP App Password (`MAIL_USERNAME`/`MAIL_PASSWORD`), Razorpay test keys (`RAZORPAY_KEY_ID`/`RAZORPAY_KEY_SECRET`), Azure Blob Storage connection string + CDN domain (`AZURE_STORAGE_CONNECTION_STRING`, `AZURE_CDN_DOMAIN`).

### 5.2 Exact Commands — Option A: Local Native (Without Docker)

Start MySQL 8.0 first, then ensure `MyCineBook/.env` points `DB_HOST=127.0.0.1` and `*_SERVICE_URL=http://localhost:<port>`. Run each service from `MyCineBook/<service>` (so `spring.config.import: optional:file:../.env[.properties]` resolves `MyCineBook/.env`):

```powershell
# Terminal 1 — api-gateway (8080)
cd MyCineBook\api-gateway
mvn spring-boot:run

# Terminal 2 — auth-service (8081)
cd MyCineBook\auth-service
mvn spring-boot:run

# Terminal 3 — catalog-service (8082)
cd MyCineBook\catalog-service
mvn spring-boot:run

# Terminal 4 — booking-service (8083)
cd MyCineBook\booking-service
mvn spring-boot:run

# Terminal 5 — payment-service (8084)
cd MyCineBook\payment-service
mvn spring-boot:run

# Terminal 6 — notification-service (8085)
cd MyCineBook\notification-service
mvn spring-boot:run

# Terminal 7 — admin-service (8086)
cd MyCineBook\admin-service
mvn spring-boot:run

# Terminal 8 — cinebook-frontend (5173 in Vite dev mode)
cd MyCineBook\cinebook-frontend
# Set VITE_API_BASE_URL=http://localhost:8080 in cinebook-frontend\.env if not already set
npm run dev
```

*(Memory-constrained alternative: pre-build with `mvn -f MyCineBook\<service>\pom.xml clean package -DskipTests` and run each JAR with capped heap: `java -Xms64m -Xmx192m -XX:+UseSerialGC -jar target\<service>-1.0.0.jar`.)*

VS Code launch configurations also exist in `MyCineBook/.vscode/launch.json` for all 7 Spring Boot apps (with `envFile: "${workspaceFolder}/.env"` and JMX enabled on 5 of them: ports `55724`, `55729`, `55743`, `55757`, `55787`).

### 5.3 Exact Commands — Option B: Docker Compose (When Docker Desktop Is Running)

```powershell
cd MyCineBook
docker compose up --build
```

> **Caveat (verified from `MyCineBook/docker-compose.yml`):** Service URLs in `MyCineBook/.env` must use Docker DNS names (e.g., `http://auth-service:8081`) rather than `localhost`, because containers have isolated loopback interfaces. Additionally, `cinebook-frontend/Dockerfile` does not pass `VITE_API_BASE_URL` during `docker compose up` (it is only passed in `.github/workflows/deploy.yml:75`), so the browser bundle falls back to `http://localhost:8080`.

---

## 6. Feasibility Assessment: Windows 11 with 8 GB RAM (No Docker Initially)

### 6.1 Estimated Memory Budget (All Services Simultaneously)

> *Note:* Actual runtime RSS measurements were **not** taken because services were not started in Phase 0. Estimates below are standard JVM/Node/MySQL footprints for Spring Boot `3.3.5` + Hibernate/JPA.

| Component | Count | Typical Uncapped RAM | Heap-Tuned Native RAM |
| :--- | :---: | :---: | :---: |
| Windows 11 OS + background apps | 1 | ~2.5–3.2 GB | ~2.5–3.0 GB |
| IDE / VS Code + terminal tabs + browser | 1 | ~1.0–1.8 GB | ~0.8–1.2 GB |
| MySQL 8.0 Server | 1 | ~0.4–0.6 GB | ~0.25–0.35 GB (`innodb_buffer_pool_size=128M`) |
| 6 JPA Spring Boot services (`auth`, `catalog`, `booking`, `payment`, `admin`, plus `api-gateway` WebFlux) + `notification` | 7 | ~2.1–3.2 GB (~300–450 MB each) | ~1.5–1.9 GB (`-Xmx192m`–`256m`, `SerialGC`) |
| `cinebook-frontend` (Vite dev server) | 1 | ~0.15–0.3 GB | ~0.15–0.2 GB |
| **Total (MyCineBook only)** | **9 processes + OS** | **~6.2–9.1 GB** | **~5.2–6.7 GB** |

### 6.2 Verdict

- **Running ALL of `MyCineBook` natively on Windows 11 / 8 GB RAM (without Docker):** **Tight but feasible *only* with JVM heap capping** (`-Xms64m -Xmx192m -XX:+UseSerialGC`), pre-built JARs (avoiding 7 concurrent Maven JVMs), low MySQL `innodb_buffer_pool_size`, and running `cinebook-frontend` as a static `npm run preview`/build if needed. Leaving JVMs uncapped alongside a heavy IDE + browser will trigger paging/swapping.
- **Running `MyCineBook` + AURA-Ops full stack (FastAPI + React + Prometheus + Loki + Grafana + Docker Desktop/WSL2) simultaneously on 8 GB RAM:** **NOT comfortable / high OOM risk.** WSL2 + Docker Desktop alone typically reserves 2–4 GB.
- **Recommended strategies for 8 GB RAM:**
  1. Run only the **critical-path subset** for specific experiments (e.g., `mysql` + `api-gateway` + `auth-service` + `catalog-service` + `booking-service` + `payment-service`, omitting `admin-service` and `notification-service` when not testing them).
  2. Keep `MyCineBook` native with capped JAR heaps rather than Docker Compose.
  3. On **this specific host machine (~15.7 GB physical RAM, Docker `29.6.1` installed)**, running the full stack including observability is **much more viable** (though exact usage remains to be measured in Phase 1).

---

## 7. Scope Boundaries & Approved Deviations (Phases 0–3)

- **Zero business-logic edits in `MyCineBook/`:** All controllers, entities, DTOs, services, and database schemas remain untouched (`BASELINE_KNOWN` flaws preserved for research evaluation).
- **Approved Option A (Phase 3 Minimal Observability):** Added `spring-boot-starter-actuator` and `micrometer-registry-prometheus` to the 7 `MyCineBook/*/pom.xml` files plus `/actuator/health` and `/actuator/prometheus` security permit rules in 5 resource services. Management endpoints run on internal Docker port `9091` only (`docker-compose.cinebook.override.yml`), alongside mounted OpenTelemetry Java Agent `v2.11.0`.
- **Docker Execution Choice (Approved Option 1):** Stopped 7 conflicting native JDK-24 processes (`8080`–`8086`) and run `MyCineBook` (`mycinebook` project) + staged `observability/` (`compose.observability.yml`) inside Docker Desktop (**`3,504.45 MiB` / ~`3.42 GiB`** total RSS for all 15 containers on `2026-12-26`, within `7.602 GiB` WSL2 ceiling; host `15.69 GB` RAM, **`0.49 GB` free**, `67.24 GB` disk free).
- **Secrets & Persistence Safety:** Zero credentials or `.env` secrets are exposed in repo docs; `mycinebook_db_data` is preserved (`no docker compose down -v`). `aura_ops_app` holds zero grants on `cinebook_*` schemas.
- **Current Implementation State (`2026-12-26`):** Phases 0–12C complete (authorized scope) including FastAPI backend, `aura_ops` (`18` tables, Alembic `0001–0007`), Argon2id auth + CSRF, ML anomaly detection, RCA (`ranker-v1.1`), active diagnostics (`9` probes), behavioral invariants (`INV-01..11` + `InvariantScheduler`), `SIMULATION_ONLY` remediation, and React dashboard (`2,874` modules). Phase 12D plan & safety policy are ready (`docs/PHASE_12D_IMPLEMENTATION_PLAN.md`, `docs/EXPERIMENT_SAFETY.md`) pending developer approval.

## 8. Phase 0–3 Documentation Index

- **Discovery (Phase 0):** `docs/PROJECT_CONTEXT.md`, `docs/CINEBOOK_SERVICE_INVENTORY.md`, `docs/EXISTING_SYSTEM_ANALYSIS.md`
- **Architecture & Research (Phase 1):** `docs/SRS.md`, `docs/ARCHITECTURE.md`, `docs/RESEARCH_NOVELTY.md`, `docs/DATA_MODEL.md`, `docs/API_SPECIFICATION.md`, `docs/SECURITY_AND_SAFETY.md`, `docs/EXPERIMENT_PLAN.md`, `docs/ADR/ADR-001`..`ADR-008`
- **Runtime & Observability (Phases 2–3):** `docs/PHASE_0_TO_3_AUDIT.md`, `docs/DEPLOYMENT.md`, `docs/OBSERVABILITY.md`, `docs/TELEMETRY_INVENTORY.md`, `docs/TESTING.md`, `docs/CHANGELOG.md`
