# AURA-Ops — Anomaly Detection Engine (`ANOMALY_DETECTION.md`)

> **Last Updated:** 2026-12-24  
> **Phase:** Phase 5 — Intelligent Anomaly Detection Engine  
> **Core Principle:** An anomaly is **not** automatically a root cause.

---

## 1. Detection Pipeline Architecture

```mermaid
flowchart TB
    PROM["Prometheus (:9090, Verified Phase 3 Metrics)"] --> FE["FeatureExtractor (UTC Aligned, Zero-Div Guarded)"]
    FE --> DQ["DataQualityValidator (MISSING / STALE / INVALID / INSUFFICIENT_DATA)"]
    DQ --> BL["Rolling Baseline Engine (Excludes Current Point, 3*IQR Clip)"]
    DQ --> T["StaticThresholdDetector (Persistence & Recovery Margin)"]
    BL --> Z["RollingZScoreDetector (One/Two-Sided, std=0 Safe)"]
    DQ --> IF["IsolationForestDetector (Per-Service, Deterministic Seed)"]
    T & Z & IF --> POL["Explicit Policy Decision (Preserves Disagreements)"]
    POL --> SEV["Severity Classifier (LOW / MEDIUM / HIGH / CRITICAL)"]
    SEV --> DEDUP["Anomaly & Incident Deduplication (Cooldown Window)"]
    DEDUP --> DB[("MySQL aura_ops: anomalies, incidents, evidence_references, audit_events")]
```

---

## 2. Implemented Detectors & Mathematical Formulations

### 2.1 Static Threshold Detector (`threshold-v1.0`)
- Supports upper/lower warning and critical limits, configurable `consecutive_required` persistence (suppresses short transient spikes), and cooldown intervals.
- **Configured initial defaults** (`DEFAULT_THRESHOLD_RULES` — engineering starting points, **not** claimed as experimentally validated):
  - `process_cpu_usage`: warn `0.75`, crit `0.90`, consecutive `2`
  - `http_error_ratio`: warn `0.05`, crit `0.15`, consecutive `2`
  - `http_latency_p95`: warn `1.5s`, crit `3.0s`, consecutive `2`
  - `db_pool_utilization`: warn `0.80`, crit `0.95`, consecutive `2`
  - `jvm_threads_live`: warn `180`, crit `250`, consecutive `2`

### 2.2 Rolling Z-Score Detector (`zscore-v1.1`)
$$Z = \frac{x - \mu}{\max(\sigma, \sigma_{\min})}$$
- $\mu, \sigma$ are computed strictly from **prior** observations in the rolling window (`[5m, 15m, 30m, 60m]`, configurable default `15m`), excluding $x$ to prevent self-leakage.
- **Near-zero variance stabilization:** Metric-specific `DEFAULT_MIN_STD` and `DEFAULT_MIN_ABS_DELTA` floors plus an idle-to-active guard suppress noise explosions (such as `Z=43236.24` on `api-gateway` `http_request_rate`). Unfloored `raw_z_score` is preserved in `metadata` and `use_variance_floor=False` reproduces the original baseline.
- **Contamination guard:** Optional `3 × IQR` outlier clipping removes extreme spikes from the baseline statistics.
- **One-sided vs. two-sided:** Latency, error rate/ratio, CPU, and DB pool utilization use one-sided upper detection; symmetric metrics (`jvm_heap_used_bytes`, `jvm_threads_live`, `http_request_rate`) use two-sided $|Z| \ge \tau_z$.
- **Zero-std protection:** Constant metrics ($\sigma = 0$) never trigger division-by-zero or fabricate `∞` Z-scores.
- **Interpretation note:** Z-score values are standardized deviations, **never** calibrated probabilities.

### 2.3 Isolation Forest Detector (`iforest-v1.0`)
- Unsupervised multivariate outlier detection via `sklearn.ensemble.IsolationForest` (`n_estimators=100`, `n_jobs=1`, `random_state=42`, `StandardScaler`).
- **Model safety:** Trained exclusively in-memory from validated local Prometheus windows — **never** loads untrusted serialized pickles.
- **Honest readiness:** Reports `MODEL_NOT_READY` whenever fewer than `min_training_samples` (default `20`) aligned observations exist (e.g., `frontend`, `mysql-db`, or cold-started services).
- **Hyperparameter note:** `contamination` (`0.05` default) is an operational decision threshold, **not** the true production anomaly rate.

---

## 3. Automatic Incident Creation & Deduplication Workflow

```mermaid
sequenceDiagram
    participant Sched as Scheduler / Operator
    participant AS as AnomalyService
    participant Eng as DetectionEngine
    participant DB as MySQL aura_ops

    Sched->>AS: run_detection(window, step)
    AS->>Eng: evaluate_service(features)
    Eng-->>AS: Independent results + policy + disagreements
    alt Policy flags VALID anomaly
        AS->>DB: Find open AUTO_DETECTED incident within cooldown
        opt None found
            AS->>DB: Create AUTO_DETECTED incident + AUDIT(INCIDENT_OPENED)
        end
        AS->>DB: Deduplicate anomaly by dedup_key + cooldown
        AS->>DB: Persist EvidenceReference + Anomaly + AUDIT(ANOMALY_DETECTED)
    end
```

- Differentiates `source="AUTO_DETECTED"` from `MANUAL_TEST` incidents.
- **Never** auto-resolves an incident from a single normal observation.
- **Never** triggers automated remediation (deferred to later phases).
