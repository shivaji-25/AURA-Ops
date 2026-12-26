# System Overview Architecture (`SYSTEM_OVERVIEW_ARCHITECTURE.md`)

```mermaid
flowchart LR
    subgraph Target["MyCineBook Target System"]
        GW["api-gateway :8080"]
        SVCS["6 Spring Boot Services"]
        FE["frontend :80"]
        DB["cinebook mysql-db :3307"]
    end

    subgraph Obs["Observability Stack (127.0.0.1)"]
        PROM["Prometheus :9090 (3s scrape)"]
        LOKI["Loki :3100"]
        TEMPO["Tempo :3200"]
        GRAF["Grafana :3000"]
        ALLOY["Alloy :12345"]
    end

    subgraph Backend["AURA-Ops FastAPI :8000"]
        HM["RealtimeHealthMonitor (3s)"]
        OV["OverviewService"]
        TEL["TelemetryService"]
        MYSQL["aura_ops MySQL (18 tables)"]
    end

    subgraph UI["React System Overview :5173"]
        HL["useLiveHealth (3s)"]
        OD["useOverviewData (10s / 15s)"]
        PAGE["OverviewPage (Sections A-I)"]
    end

    SVCS -->|"/actuator/prometheus (internal :9091)"| PROM
    GW --> PROM
    PROM -->|"/api/v1/targets (3s)"| HM
    FE -->|"http_probe (3s)"| HM
    DB -->|"mysql_ping (3s)"| HM
    HM -->|"transitions + 60s heartbeat"| MYSQL
    HM -->|"GET /api/v1/services/health/live"| HL
    OV -->|"GET /api/v1/overview/summary, /activity"| OD
    MYSQL --> OV
    PROM --> TEL
    LOKI -->|"30s cached errors"| TEL
    TEMPO --> TEL
    GRAF --> TEL
    TEL -->|"GET /api/v1/telemetry/overview"| OD
    HL --> PAGE
    OD --> PAGE
```

- **Decoupled polling tiers:**
  - Health snapshot: `3s` (`GET /api/v1/services/health/live`)
  - KPI summary + activity: `10s` (`GET /api/v1/overview/summary`, `/api/v1/overview/activity`)
  - Performance charts + matrix: `15s` (`GET /api/v1/telemetry/overview`, `10s` server cache)
  - Redacted Loki errors: `30s` server-side cache
  - Traces: on-demand / verified separately via Tempo
- **Security:** HttpOnly cookie + CSRF double-submit auth (`VIEWER+`), zero `localStorage` JWTs, zero Docker socket, zero public Actuator ports, `SIMULATION_ONLY` remediation.
