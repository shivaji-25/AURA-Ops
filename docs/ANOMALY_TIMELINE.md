# AURA-Ops — Module 04 Anomaly Timeline (`ANOMALY_TIMELINE.md`)

> **Last Updated:** 2026-12-26  
> **Scope:** Module 04 — Anomaly Timeline (end-to-end UI, detection engine, ML status, Prometheus timeline, Loki logs, Tempo traces, behavioral invariants, incident & RCA links).

## 1. Architecture & Refresh Tiers
- **Backend Detection Pipeline (unchanged core math):** Prometheus telemetry → normalization → feature extraction → data quality validation → rolling baseline (`zscore-v1.1`, excluding current sample) → `StaticThresholdDetector` + `RollingZScoreDetector` + `IsolationForestDetector` → scoring & severity → deduplication → MySQL `anomalies` + `evidence_references` + `incidents`.
- **Behavioral Invariants (`INV-01..INV-11`):** Only verified `FAILED` evaluations produce `BEHAVIORAL_ANOMALY` rows (`detector_name="INVARIANT"`). `INSUFFICIENT_EVIDENCE` is never flagged as failure.
- **Polling (`useAnomaliesData`):**
  - Anomaly list & full-dataset analytics: **`5s`**
  - Interactive metric timeline chart: **`10s`**
  - Isolation Forest model & scheduler status: **`30s`**
  - Anomaly details drawer (Loki logs + Tempo traces): **on demand**
  - **Never** calls `POST /detection/run` or `POST /detection/train` automatically on refresh.

## 2. REST Endpoints (`backend/app/api/routes/anomalies.py`)
- `GET /api/v1/anomalies/analytics` (`VIEWER+`): full-dataset KPIs & 6 chart datasets (matching filters).
- `GET /api/v1/anomalies/timeline?service={svc}&metric_key={key}&window_minutes={5..1440}` (`VIEWER+`): real Prometheus points (no fake interpolation; gaps preserved) + anomaly markers + deep-linked `grafana_url`.
- `GET /api/v1/anomalies/export` (`VIEWER+`): formula-injection-safe CSV export.
- `GET /api/v1/anomalies/{anomaly_id}/details` (`VIEWER+`): anomaly metadata, deviation, linked incident, linked evidence, latest RCA summary, redacted Loki logs (`summary_redacted`), Tempo traces, Grafana deep-link.
- `GET /api/v1/anomalies` (`VIEWER+`): enriched with `service_name`, filterable by `service_id`, `incident_id`, `severity`, `detector_name`, `signal_type`, `metric_or_event_key`, `has_incident`, `q`, `from_utc`/`to_utc`, sortable, paginated.
- Preserved: `GET /anomalies/summary`, `GET /anomalies/service/{id}`, `GET /anomalies/{id}`, `GET /detection/{status,baselines,models}`, `POST /detection/run` (`OPERATOR+`), `POST /detection/train` (`ADMIN`).
