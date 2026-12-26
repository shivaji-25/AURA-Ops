# ADR-008: Profiled Local-First Deployment for Windows 11 / 8 GB RAM

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
The target development environment constraint is a **Windows 11 laptop with 8 GB RAM** and zero paid cloud/VPS services (even though the current discovery host happens to have ~15.69 GB RAM and Docker `29.6.1` installed). Running 7 Spring Boot JVMs + MySQL + React + Prometheus + Loki + Promtail + OTel Collector + Tempo + Grafana + FastAPI simultaneously will exhaust 8 GB RAM.

## Decision
Use **staged Docker Compose profiles** (`metrics`, `logging`, `tracing`, `experiment`) paired with a **native, heap-capped `core` option** (`-Xms64m -Xmx192m -XX:+UseSerialGC` on `MyCineBook` JARs, `innodb_buffer_pool_size=128M` on a single shared MySQL `8.0` server). Require that AURA-Ops functions gracefully when optional profiles are stopped.

## Alternatives Considered
1. **Require cloud VPS / managed Kubernetes:** Rejected — violates zero-cost local-first constraint.
2. **Single monolithic `docker-compose.yml` launching everything:** Rejected — high OOM/thrashing risk on 8 GB Windows 11 (WSL2 alone reserves 2–4 GB).

## Justification
Guarantees that every teammate and examiner on an 8 GB laptop can develop, test, and reproduce each baseline configuration sequentially while allowing 16 GB hosts to run multiple profiles simultaneously.

## Consequences
- **Positive:** Reproducible on modest student hardware; naturally creates clean experimental conditions per baseline (`B1`–`B8`).
- **Negative:** Slightly more operational discipline to start/stop profiles between experiments; actual RSS budgets must be measured in Phase 2.
