# ADR-005: Lightweight Statistical-First Anomaly Detection

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
Running deep-learning time-series models (Transformers/LSTMs) on an 8 GB RAM Windows 11 laptop alongside Spring Boot microservices is slow, opaque, and memory-heavy. Moreover, research evaluation requires clear, reproducible baselines before considering heavier models.

## Decision
Start with **lightweight, interpretable statistical detectors** behind a pluggable `AnomalyDetector` interface:
1. Rolling **Z-score / Modified Z-score (MAD)** for latency and throughput spikes.
2. **EWMA** control charts for gradual drift.
3. **Static SLO / error-rate thresholds** (e.g., 5xx ratio, `up == 0`).
4. **Log pattern burst counters** via LogQL (e.g., `WARN`/`ERROR`/`401` spikes).
Keep **Isolation Forest** (`scikit-learn`) as an *optional* pluggable baseline for Experiment 1 comparison.

## Alternatives Considered
1. **Deep-learning detectors (LSTM/Autoencoder/Prophet):** Rejected for core pipeline — high RAM/training requirements, harder to interpret, and excessive data demands for local fault-injection runs.
2. **Static thresholds only:** Rejected — misses contextual spikes and gradual degradations.

## Justification
Fast (`< 10 ms` per window), zero GPU required, interpretable parameters, low RAM, and ideal for isolating the contribution of active observability and behavioral invariants in ablations.

## Consequences
- **Positive:** Tiny footprint; deterministic unit tests; transparent threshold tuning.
- **Negative:** May miss complex high-dimensional multivariate patterns (partially offset by behavioral invariants and optional Isolation Forest comparison).
