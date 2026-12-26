# ADR-008: Profiled Local-First Deployment for Windows 11 (Updated `2026-12-26`)

- **Status:** Proposed (Pending Developer Sign-Off — NOT auto-accepted)
- **Date:** 2026-12-24 *(revised 2026-12-26 with verified host measurements)*

## Context
Original Phase 0/1 design assumed an 8 GB RAM Windows 11 constraint. Verified local development hardware is **Windows 11, 15.69 GB physical RAM, 12 logical processors, Docker `29.6.1` + WSL2 (`7.602 GiB` container memory cap)**. Promtail was replaced by **Grafana Alloy** (`v1.5.1`). Running all `15/15` containers currently consumes **`~3.53–3.61 GiB` RSS**, leaving **`~0.65–0.83 GB` free host RAM** alongside IDE and browser workloads — making a duplicate 15-container stack infeasible locally.

## Decision
Use **staged Docker Compose profiles** (`metrics`, `logging`, `tracing`, optional `exporters`) on a single shared MySQL `8.0` server, keeping optional exporters (`mysqld-exporter:64m`, `nginx-exporter:32m`) stopped unless RAM permits, and running the FastAPI backend (`~140 MB` WS) and Vite frontend outside Docker.

## Alternatives Considered
1. **Require cloud VPS / managed Kubernetes:** Rejected — violates zero-cost local-first constraint.
2. **Duplicate 15-container isolated experiment stack:** Rejected locally — exceeds free host RAM (`0.65–0.83 GB`). Minimal subset (`experiments/compose/docker-compose.isolated-exp.yml`) is prepared for hosts with `>=2.0 GB` free RAM.

## Justification
Keeps the entire verified stack reproducible on a single developer laptop without paid infrastructure while keeping Grafana Alloy, Loki, Tempo, and Prometheus available for realistic telemetry.

## Consequences
- **Positive:** Verified `15/15` containers running (`3.53 GiB` RSS); graceful degradation when optional profiles stop.
- **Negative:** Live isolated fault injection (`Tier B`) requires closing heavy desktop apps or moving to a higher-RAM host/VM.
