# AURA-Ops — Phase 5 Final Stabilization & Verification Report

> **Date:** 2026-12-24  
> **Scope:** Stabilization of Problems 1–5 prior to Phase 6 (Root-Cause Analysis).  
> **Zero `MyCineBook/` business-logic edits | Zero destructive DB operations | Zero audit deletions.**

---

## 1. Regression Verification Summary

- **Pre-stabilization full suite (`task-1000`, after 45s Tempo poll + exact cross-service TraceQL):** **`29 passed, 0 failed`** (`86.51s`).
- **Exact TraceQL cross-service filter:** `{resource.service.name="api-gateway"} && {resource.service.name="admin-service"}` with server-side `&start=&end=` timestamps prevents actuator scrapes and historical traces from interfering.
- **Post-stabilization full suite (`task-1040`):** **`29 passed, 0 failed`** (`exit code 0`, `311.76s`). Two full combined single-execution runs (`task-1000` + `task-1040`) are now verified green.

---

## 2. Problem 1 — Near-Zero Z-Score Variance Stabilization (`zscore-v1.1`)

- **Root Cause:** During steady idle windows on `api-gateway`, `http_request_rate` had near-zero standard deviation (`σ ≈ 1e-6`), turning a small idle-to-active transition into `Z = 43236.2425`.
- **Implemented Safeguards ([zscore_detector.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/detection/zscore_detector.py)):**
  - Metric-specific minimum standard deviation floor (`DEFAULT_MIN_STD`, e.g., `http_request_rate: 0.05`, `process_cpu_usage: 0.02`, `http_latency_p95: 0.05`).
  - Minimum meaningful absolute deviation (`DEFAULT_MIN_ABS_DELTA`, e.g., `http_request_rate: 0.25 req/s`, `http_latency_p95: 0.15 s`).
  - Idle-to-active wakeup guard (`baseline.mean <= 0.15` and `|delta| < min_abs_delta`).
  - Optional `consecutive_required` persistence confirmation.
  - **Research reproducibility:** Original unfloored formula is preserved via `use_variance_floor=False` **and** logged alongside every result in `metadata["raw_z_score"]`.
- **Verification:** New unit tests confirm zero variance, near-zero idle-to-active suppression, genuine sustained 10× spike detection, and reproducible unfloored baseline mode. Live stabilized sweep reported **`anomalies_flagged: 0`** during normal traffic.

---

## 3. Problem 2 — Detector Disagreement Preservation

- Independent outputs from `THRESHOLD`, `ZSCORE`, and `ISOLATION_FOREST` remain preserved separately (never collapsed into root-cause probabilities).
- Earlier live disagreement captured (`admin-service`: flagged by `ZSCORE`, normal by `THRESHOLD` & `ISOLATION_FOREST`) and returned cleanly in `RUN_ALL.disagreements` for Phase 6 RCA / Phase 7 uncertainty research.

---

## 4. Isolation Forest Readiness Assessment (`TRAINED` vs `EVALUATED`)

Preserved API-compatible `status` (`READY` / `MODEL_NOT_READY`) and added `readiness_stage` (`MODEL_NOT_READY` | `TRAINED` | `EVALUATED`), `temporal_coverage_minutes`, and `workload_coverage`:

| Service | `status` | `readiness_stage` | Samples (`60m`) | Temporal Coverage | Workload Warning |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `api-gateway` | `READY` | `TRAINED` | `221` | `60.0 min` | `ADEQUATE` |
| `notification-service` | `READY` | `TRAINED` | `224` | `60.0 min` | `ADEQUATE` |
| `payment-service` | `READY` | `TRAINED` | `221` | `60.0 min` | `ADEQUATE` |
| `catalog-service` | `READY` | `TRAINED` | `58` | `41.0 min` | `LOW_SAMPLE_WARNING` |
| `admin-service` | `READY` | `TRAINED` | `43` | `40.75 min` | `LOW_SAMPLE_WARNING` |
| `booking-service` | `READY` | `TRAINED` | `42` | `40.75 min` | `LOW_SAMPLE_WARNING` |
| `auth-service` | `READY` | `TRAINED` | `41` | `40.75 min` | `LOW_SAMPLE_WARNING` |
| `frontend` | `MODEL_NOT_READY` | `MODEL_NOT_READY` | `0` | `0.0 min` | `NONE` (no exporter) |
| `mysql-db` | `MODEL_NOT_READY` | `MODEL_NOT_READY` | `0` | `0.0 min` | `NONE` (no exporter) |

*None are marked `EVALUATED` — ground-truth labeled fault evaluation belongs to Phase 11/12.*

---

## 5. Problem 5 — Missing Telemetry Breakdown (`23/106` checks; `19` non-valid series)

Zero Prometheus query or scrape failures were observed. All non-valid entries were legitimate:

| Classification | Count (Series) | Services / Metrics |
| :--- | :---: | :--- |
| **Missing exporter** | `2` | `frontend` (nginx), `mysql-db` (no `mysqld_exporter`) |
| **Zero 4xx/5xx errors emitted** (`MISSING` + derived `INSUFFICIENT_DATA`) | `10` | `auth`, `catalog`, `booking`, `payment`, `notification` (`http_error_rate`, `http_error_ratio`) |
| **Idle services (zero HTTP requests since boot)** | `4` | `payment-service`, `notification-service` (`http_request_rate`, `http_latency_p95`) |
| **Quiet-window latency (`STALE` > 180s)** | `3` | `auth-service` (23), `booking-service` (23), `admin-service` (24) (`http_latency_p95`) |
| **Query / Scrape failure** | **`0`** | None |

---

## 6. Problem 4 — Performance Optimization (Before vs. After)

| Run | Mechanism | Total `RUN_ALL` Time | Speedup |
| :--- | :--- | :---: | :---: |
| **Before (`task-948`)** | Sequential per-metric `httpx.Client` (new TCP socket per query) | **`51,849.2 ms` (`51.85 s`)** | `1.0×` |
| **After (`task-1025`)** | Keep-alive `httpx.Client` pool + bounded `ThreadPoolExecutor(max_workers=4)` | **`2,394.2 ms` (`2.39 s`)** | **`21.7×` (`-95.4%`)** |

- DB writes remain strictly single-threaded; `DetectionScheduler` enforces non-overlapping sweeps via `asyncio.Lock`.
- Real child Python interpreter RSS (measured earlier via `Get-Process` on PID `13032`): **`171.2 MB` WS / `6.78 s` CPU**.

---

## 7. Incident, Evidence & Audit Integrity

- Live `audit/verify-chain`: **`{'intact': True, 'checked_count': 32, 'first_broken_id': None}`**.
- Existing `MANUAL_TEST` (`1`, `2`) and `AUTO_DETECTED` (`3`–`7`) incidents and 8 anomaly records preserved untouched.
- Zero unauthorized deletion, zero schema edits to `MyCineBook/`, and zero arbitrary shell/query endpoints.

---

## 8. Remaining Limitations & Phase 6 Readiness

- `auth`, `catalog`, `booking`, and `admin` carry `LOW_SAMPLE_WARNING` (`41–58` samples) until longer steady-state history accumulates.
- `frontend` and `mysql-db` remain intentionally exporter-less (`MISSING`).
- **Phase 6 Readiness:** **Ready** — stabilized, fast (`2.39s` full sweep), deterministic, and audit-verified.
