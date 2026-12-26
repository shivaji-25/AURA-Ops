# ADR-002: Python and FastAPI Backend

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
AURA-Ops requires REST APIs, async HTTP polling (Prometheus/Loki/Tempo), probability/entropy calculations, pluggable anomaly detectors, statistical calibration, and experiment evaluation scripts — all within a tight Windows 11 / 8 GB RAM budget.

## Decision
Implement the AURA-Ops backend in **Python** using **FastAPI**, Pydantic v2, `httpx`, and SQLAlchemy ORM.

## Alternatives Considered
1. **Java / Spring Boot (matching `MyCineBook`):** Rejected — higher baseline JVM RAM footprint (~300–450 MB vs ~60–150 MB for Python/Uvicorn) and weaker ecosystem for Bayesian calibration, anomaly detection, and research plotting.
2. **Node.js / Express:** Rejected — less ergonomic for scientific computing, statistical detectors, and reproducible evaluation scripts.

## Justification
FastAPI delivers typed request/response validation, auto-generated OpenAPI docs, async I/O for telemetry queries, low idle RAM, and direct access to Python's scientific stack (`numpy`, optional `scikit-learn`, `scipy`).

## Consequences
- **Positive:** Lower memory footprint; fast iteration; seamless alignment between backend logic and evaluation notebooks/scripts.
- **Negative:** Polyglot repository (Java for `MyCineBook`, Python for AURA-Ops, JS/React for both frontends); must watch Python version compatibility (host currently has Python `3.14.3`).
