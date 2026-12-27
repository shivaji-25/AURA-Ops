# AURA-Ops

**Active Uncertainty-Guided Root-Cause Analysis and Verified Remediation in Self-Healing Cloud Applications** — built around the **MyCineBook** Spring Boot microservices target system.

> **Current Status:** Phases **0–12F Complete + Phase 13 Core Recovery Workflow `[0.13.0]`** (`113` OpenAPI ops, `SIMULATION_ONLY`, migration `0009` & external email pending approval)

---

## Repository Structure

```text
AURA-Ops/
├── .github/                               # Repository workflows
├── MyCineBook/                            # Target Spring Boot 3.3.5 + React 19 + MySQL 8.0 app
├── backend/                               # Modular Python 3.14 FastAPI backend (Phase 4 complete)
├── frontend/                              # React + Vite AURA-Ops dashboard scaffold (UI phase)
├── observability/                         # Staged Prometheus, Grafana, Loki, Alloy, OTel Collector, Tempo
│   ├── prometheus/                        # prometheus.yml & alerts.yml
│   ├── grafana/                           # Provisioned datasources & CineBook dashboard JSON
│   ├── loki/                              # loki-config.yml (72h retention)
│   ├── log-collector/                     # config.alloy (Docker SD + PII/secret redaction)
│   ├── opentelemetry/                     # otel-collector-config.yaml (internal :4317/:4318)
│   ├── tracing/                           # tempo.yaml (24h retention)
│   └── compose.observability.yml          # Profiled stack (metrics, logging, tracing)
├── experiments/                           # Fault injection & evaluation harness (Phase 11)
├── tests/                                 # Automated FastAPI & live observability E2E tests
│   └── observability/
│       └── test_observability_e2e.py
├── docs/                                  # Complete Phase 0–3 design, verification & runbook suite
├── docker-compose.cinebook.override.yml   # Non-invasive MyCineBook runtime + OTel/Actuator override
└── README.md
```

---

## Running `MyCineBook` + Observability Locally (Verified Commands)

### 1. Start `MyCineBook` (`mycinebook` Compose Project)

```powershell
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d --wait mysql-db
docker compose -p mycinebook --env-file MyCineBook/.env -f MyCineBook/docker-compose.yml -f docker-compose.cinebook.override.yml up -d auth-service catalog-service booking-service payment-service notification-service admin-service api-gateway frontend
```

### 2. Start Staged Observability Stack (Bound to `127.0.0.1` Only)

First copy `observability/.env.example` to `observability/.env` and set local Grafana credentials.

```powershell
docker compose -f observability/compose.observability.yml --env-file observability/.env --profile metrics --profile logging --profile tracing up -d
```

- **CineBook Frontend / API Gateway:** `http://localhost:80` | `http://localhost:8080`
- **Grafana (`CineBook — Application Observability`):** `http://127.0.0.1:3000`
- **Prometheus:** `http://127.0.0.1:9090` | **Loki:** `http://127.0.0.1:3100` | **Alloy:** `http://127.0.0.1:12345` | **Tempo:** `http://127.0.0.1:3200`
- **Internal-only (unpublished on host):** `notification-service:8085`, Spring Boot Actuator `:9091`, `otel-collector:4317/4318`.

### 3. Run Automated Verification Tests

```powershell
.\backend\.venv\Scripts\pytest.exe tests -v
```

---

## Documentation Index

- **Architecture & Research:** [docs/ARCHITECTURE.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/ARCHITECTURE.md), [docs/SRS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/SRS.md), [docs/DATA_MODEL.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/DATA_MODEL.md), [docs/API_SPECIFICATION.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/API_SPECIFICATION.md), [docs/SECURITY_AND_SAFETY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/SECURITY_AND_SAFETY.md), [docs/RESEARCH_NOVELTY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/RESEARCH_NOVELTY.md), [docs/EXPERIMENT_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_PLAN.md), [docs/ADR/README.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/ADR/README.md)
- **Discovery & Audit:** [docs/PROJECT_CONTEXT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PROJECT_CONTEXT.md), [docs/PROJECT_STATUS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PROJECT_STATUS.md), [docs/PHASE_0_TO_3_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PHASE_0_TO_3_AUDIT.md), [docs/CINEBOOK_SERVICE_INVENTORY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/CINEBOOK_SERVICE_INVENTORY.md), [docs/EXISTING_SYSTEM_ANALYSIS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXISTING_SYSTEM_ANALYSIS.md)
- **Operations & Observability:** [docs/DEPLOYMENT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/DEPLOYMENT.md), [docs/OBSERVABILITY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/OBSERVABILITY.md), [docs/TELEMETRY_INVENTORY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/TELEMETRY_INVENTORY.md), [docs/TESTING.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/TESTING.md), [docs/CHANGELOG.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/CHANGELOG.md), [docs/FINAL_BACKEND_VERIFICATION_REPORT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/FINAL_BACKEND_VERIFICATION_REPORT.md)
