# Module 04 — Anomaly Timeline Verification Report (`ANOMALY_TIMELINE_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-26  
> **Scope:** Module 04 — Anomaly Timeline (`SIMULATION_ONLY` preserved; stopped before Module 05 — Root-Cause Analysis)

## 1. Live MySQL & Data Parity
- **Database:** `aura_ops` on `127.0.0.1:3307` (`18` tables, `alembic=0007_phase12b_auth_users`; least-privilege `aura_ops_app` preserved).
- **Live `aura_ops.anomalies`:** `56` total (`40` `METRIC`, `16` `BEHAVIORAL_ANOMALY`), all `56` linked to incidents (`0` unlinked).
  - By severity: `CRITICAL=23`, `HIGH=25`, `MEDIUM=1`, `LOW=7`.
  - By detector: `ZSCORE=30`, `INVARIANT=16`, `THRESHOLD=7`, `ISOLATION_FOREST=3`.
  - By service (`5` affected): `api-gateway=26`, `booking-service=18`, `catalog-service=9`, `admin-service=2`, `payment-service=1`.
  - By metric: `INV-01=16`, `http_error_ratio=13`, `http_error_rate=6`, `http_request_rate=6`, `jvm_threads_live=5`, `process_cpu_usage=5`, `multivariate_features=3`, `http_latency_p95=2`.

## 2. Live REST API Smoke Verification (`http://127.0.0.1:8000`)
| Endpoint | Auth | Status | Latency | Verified Result |
| :--- | :--- | :---: | :---: | :--- |
| `GET /api/v1/anomalies/analytics` | None | `401` | `173.3 ms` | Properly rejected unauthenticated caller |
| `GET /api/v1/anomalies/analytics` | `VIEWER` | `200` | `60.4 ms` | Exact parity: `total=56`, `behavioral_count=16`, `operational_count=40`, `linked_to_incidents=56`, `affected_services=5`, `trend=9` hourly buckets |
| `GET /api/v1/anomalies/timeline?service=api-gateway&metric_key=http_latency_p95&window_minutes=60` | `VIEWER` | `200` | `481.6 ms` | `points=61`, `markers=3`, `unit=s`, `source_available=True`, `grafana_url` present |
| `GET /api/v1/anomalies/timeline?service=bad-svc&metric_key=http_latency_p95&window_minutes=60` | `VIEWER` | `400` | `19.4 ms` | Rejects non-allowlisted service |
| `GET /api/v1/anomalies/timeline?service=api-gateway&metric_key=arbitrary_promql&window_minutes=60` | `VIEWER` | `400` | `17.9 ms` | Rejects non-allowlisted metric key |
| `GET /api/v1/anomalies?limit=5&offset=0` | `VIEWER` | `200` | `31.0 ms` | `total=56`, `5` rows returned, enriched `service_name` (`booking-service` on ID `56`) |
| `GET /api/v1/anomalies/56/details` | `VIEWER` | `200` | `802.3 ms` | `logs=2` (redacted Loki), `traces=2` (Tempo), `evidence=6`, `incident` linked, `rca=null`, `grafana_url` present |
| `GET /api/v1/anomalies/9999999/details` | `VIEWER` | `404` | `39.3 ms` | Missing anomaly properly returns `404` |
| `GET /api/v1/anomalies/export?detector_name=ZSCORE` | `VIEWER` | `200` | `70.0 ms` | `text/csv; charset=utf-8`, `31` lines (1 header + 30 `ZSCORE` rows) |
| `GET /api/v1/anomalies/summary` | `VIEWER` | `200` | `20.4 ms` | Legacy summary preserved |
| `GET /api/v1/detection/status` | `VIEWER` | `200` | `46.6 ms` | Detection engine & scheduler status returned |
| `GET /api/v1/detection/models` | `VIEWER` | `200` | `17.6 ms` | Isolation Forest readiness returned |
| `GET /api/v1/detection/baselines` | `VIEWER` | `200` | `1,032.4 ms` | Rolling baselines returned |

## 3. Automated Test & Build Results
- **Python (`task-501`, single run):** `.\backend\.venv\Scripts\python.exe -m pytest tests/unit/ tests/test_health.py experiments/tests research/tests -v` → **`103 passed, 0 failed, 1 warning` in `226.99s` (`RC=0`)**. Includes `tests/unit/test_module04_anomaly_timeline.py`.
- **Frontend Vitest (`task-500`):** **`13 passed (13)`** (`37.19s`, `TEST_EXIT=0`). Includes `AnomalyTimelinePage` KPIs, model status `READY`, RBAC (`Train Models` hidden for `OPERATOR`), and incident/RCA drawer callbacks.
- **Production Build (`task-500`):** `vite build` → **`2,882` modules transformed** (`38.11s`, `BUILD_EXIT=0`).
- **Security Hygiene Scan:** `scripts/security_hygiene_check.py` → **`SECURITY_HYGIENE_OK` (`424` tracked files, `0` secret matches, `.env.example` clean)**.

## 4. Honest Status & Known Limitations
- **Module 04 Implementation & Tests:** `VERIFIED_COMPLETE` (live APIs, MySQL parity, RBAC, formula-safe CSV, allowlisted PromQL timeline, Loki/Tempo drawer integration, tiered frontend polling).
- **Remediation Mode:** `SIMULATION_ONLY` preserved.
- **Live Browser Screenshots:** `NOT_TESTED` (Chrome remote debugging `DevToolsActivePort` unavailable on host).
- **Exporters / Externally Stopped Containers:** `cinebook-booking-service`, `cinebook-notification-service`, and `cinebook-payment-service` remain externally exited (`Exited (143)`) and were left untouched; `frontend` and `mysql-db` lack Prometheus exporters and report honestly as unavailable / `MODEL_NOT_READY`.
- **Pre-existing `audit_events` Hash-Chain Fork:** Rows `547`/`548` share `prev_hash` on the append-only table; untouched.
- **Optional Migration `0008`:** `backend/migrations/versions/0008_realtime_service_health.py` remains unapplied pending DBA credentials (`aura_ops_app` has no DDL grants).
