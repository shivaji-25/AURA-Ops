# Service Health Architecture (`SERVICE_HEALTH_ARCHITECTURE.md`)

```mermaid
flowchart TD
    CBS["CineBook Docker Services (9 components)"] --> ACT["Actuator :9091 (internal) + HTTP :80 + MySQL :3307"]
    CBS --> LOGS["Application Logs (Alloy -> Loki)"]
    CBS --> OTEL["OpenTelemetry (OTel Collector -> Tempo)"]

    ACT --> PROM["Prometheus :9090 (3s scrape / 2s timeout)"]
    PROM --> ENG["Shared RealtimeHealthMonitor (3s) + ServiceHealthEngine"]
    LOGS --> ENG
    OTEL --> ENG
    PROM --> GRAF["Grafana :3000 (cinebook-app-obs)"]
    LOGS --> GRAF
    OTEL --> GRAF

    MYSQL["aura_ops MySQL (services, incidents, anomalies, audit_events)"] <--> ENG
    ENG --> API["Health REST APIs (/services/health/live, /summary, /{id}/health, /history, /details)"]
    API --> UI["React ServiceHealthPage (3s live / 15s metrics)"]
    UI --> CARDS["5 Summary Cards"]
    UI --> DIR["Sortable Table + MeterBar Cards"]
    UI --> GRAPH["9-Node / 18-Edge Dependency Graph"]
    UI --> DET["8-Tab Service Details"]
```

- Zero duplicate background jobs: reuses Module 01's `RealtimeHealthMonitor` (`3s` non-overlapping `asyncio.Lock`).
- Zero Docker socket access; zero public Actuator exposure; `SIMULATION_ONLY` remediation.
