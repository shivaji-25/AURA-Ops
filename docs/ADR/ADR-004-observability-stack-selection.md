# ADR-004: Observability Stack Selection

- **Status:** Proposed (Pending Phase 1 Approval)
- **Date:** 2026-12-24

## Context
Phase 0 confirmed `MyCineBook` currently has zero active Prometheus metrics, zero structured centralized logs, and zero distributed traces. AURA-Ops needs open-source, local-first observability that works within 8 GB RAM via profiles.

## Decision
Adopt:
- **Prometheus** (`metrics` profile) for time-series metrics and alerting rules (3-day local retention).
- **Loki + Promtail** (`logging` profile) for label-indexed log storage (single-binary filesystem TSDB).
- **OpenTelemetry Collector + Grafana Tempo** (`tracing` optional profile) for distributed trace ingestion and storage (local filesystem).
- **Grafana** (`metrics` profile) for unified dashboarding and cross-signal exploration.

## Alternatives Considered
1. **ELK / OpenSearch stack:** Rejected — typically consumes 2–4+ GB RAM, violating the 8 GB Windows 11 constraint.
2. **Jaeger all-in-one (in-memory):** Kept as fallback only; in-memory loses traces on restart and lacks Tempo's native Grafana/Loki integration.
3. **Zipkin:** Rejected — adds another JVM process on top of 7 Spring Boot services.
4. **Commercial APM (Datadog/New Relic):** Rejected — violates zero-cost local-first requirement.

## Justification
Grafana-ecosystem tools (Prometheus + Loki + Tempo + Grafana) share lightweight single-binary footprints, native cross-linking (Metrics → Logs → Traces), and zero licensing cost.

## Consequences
- **Positive:** Low overhead when profiled; industry-standard PromQL/LogQL/TraceQL interfaces; strong paper credibility.
- **Negative:** `MyCineBook` requires opt-in instrumentation (Actuator/Micrometer, OTel Java agent) in a later approved phase to emit rich metrics and traces.
