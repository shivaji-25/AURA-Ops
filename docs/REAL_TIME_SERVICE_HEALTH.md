# AURA-Ops — Real-Time Service Health Monitoring (`REAL_TIME_SERVICE_HEALTH.md`)

> **Status:** Implemented and Verified (Authorized Scope — Live Docker stop/start latency measurement pending developer approval)  
> **Last Updated:** 2026-12-26  
> **Remediation Mode:** `SIMULATION_ONLY` (zero automatic container restarts)

---

## 1. Confirmed Root Causes of Delayed / Stale Health Updates

Before this change, stopping a CineBook Docker container could leave the service showing **`UP`** in the AURA-Ops dashboards because of five compounding issues:

1. **Startup-only MySQL registry sync:** `backend/app/main.py` called `ServiceRegistryService.sync_registry(refresh_health=True)` once at FastAPI startup. No background loop updated `services.health_status` or `services.last_seen_at` afterward (live proof: `payment-service` was `down` in Prometheus while frozen at `UP` / `10:08:23.504Z` in MySQL).
2. **`OverviewPage` read the frozen MySQL table:** `App.jsx` loaded `GET /api/v1/services` instead of a live health snapshot.
3. **Slow Prometheus scrape interval:** `observability/prometheus/prometheus.yml` scraped `mycinebook-services` every `15s` with a `5s` timeout (up to `20s` worst-case before Prometheus itself noticed a stopped target).
4. **Slow & coupled frontend polling:** `App.jsx` reloaded *all* data (including heavy charts, Loki logs, and Tempo traces) every `30s`, with no focus/visibility refresh, no live health poller, no transition notifications, and a `10s` TTL cache on `/api/v1/services/health/summary`.
5. **No failure confirmation / staleness / availability-incident lifecycle:** `service_health_engine.py` evaluated `s.last_seen_at` (frozen at startup, `300s` stale threshold) instead of Prometheus's actual `lastScrape` timestamp, had no consecutive-failure/recovery counters, and opened no deduplicated availability incidents.

---

## 2. Architecture

```text
Prometheus (/api/v1/targets, 3s scrape / 2s timeout) ──┐
Direct HTTP GET (frontend :80, 2s timeout) ────────────┼──> RealtimeHealthMonitor (3s asyncio loop, non-overlapping)
MySQL ping_database() (127.0.0.1:3307) ────────────────┤         │
Secondary deps (9s throttled: Grafana/Loki/Tempo/Alloy)┘         ├── In-memory Health Snapshot (<1 ms read)
                                                                 │       └── GET /api/v1/services/health/live (VIEWER+)
                                                                 │                 └── React useLiveHealth hook (3s poll)
                                                                 │                       ├── System Overview KPIs & Matrix
                                                                 │                       ├── Service Health & Details
                                                                 │                       ├── Dependency Graph (+ Potential Impact)
                                                                 │                       └── Deduplicated Live Notifications
                                                                 └── On meaningful transition ONLY (and 60s UP heartbeat):
                                                                         ├── MySQL services (health_status, last_seen_at)
                                                                         ├── MySQL audit_events (SERVICE_HEALTH_CHANGED)
                                                                         └── MySQL incidents (dedup health:down:<service>)
```

### Security & Safety Guarantees
- **No Docker socket** mounted into the backend.
- **No public Actuator ports** (`:9091` remains internal-only on `mycinebook_default`).
- **No arbitrary Docker commands** or automatic container restarts.
- **Preserves `SIMULATION_ONLY`** remediation and RBAC (`VIEWER+` on `/api/v1/services/health/live`).
- **Least-privilege MySQL respected:** runtime persists via `UPDATE services` and append-only `INSERT audit_events` (`aura_ops_app` has zero `ALTER` privileges). An optional, additive Alembic migration (`0008_realtime_service_health.py`) is provided for future DBA execution.

---

## 3. Configuration (`backend/app/core/config.py`)

| Setting | Default | Purpose |
| :--- | :---: | :--- |
| `HEALTH_MONITOR_ENABLED` | `true` | Enable background real-time monitor |
| `HEALTH_CHECK_INTERVAL_SECONDS` | `3.0` | Monitor cycle interval |
| `HEALTH_CHECK_TIMEOUT_SECONDS` | `2.0` | Per-probe timeout |
| `HEALTH_FAILURE_THRESHOLD` | `2` | Distinct failed checks to confirm `DOWN` |
| `HEALTH_RECOVERY_THRESHOLD` | `2` | Distinct healthy checks to confirm `UP` |
| `HEALTH_MAX_CONCURRENCY` | `4` | Bounded thread pool size |
| `HEALTH_STALE_AFTER_SECONDS` | `15.0` | Max sample age before `STALE` / `UNKNOWN` |
| `HEALTH_DEPENDENCY_CHECK_INTERVAL_SECONDS` | `9.0` | Secondary dependency check cadence (Grafana/Loki/Tempo/Alloy) |
| `HEALTH_MYSQL_PROBE_ENABLED` | `true` | Lightweight `ping_database()` for `mysql-db` |
| `HEALTH_FRONTEND_PROBE_ENABLED` | `true` | Lightweight `GET http://localhost:80/` for `frontend` |
| `HEALTH_ALLOY_URL` | `http://127.0.0.1:12345` | Grafana Alloy readiness endpoint |
| `HEALTH_OTEL_COLLECTOR_URL` | `""` | Internal-only by default (reports `UNKNOWN` honestly) |
| `HEALTH_INCIDENT_COOLDOWN_SECONDS` | `60` | Cooldown window for availability incident dedup |

---

## 4. Monitored Components

- **CineBook (9 components):** `api-gateway`, `auth-service`, `catalog-service`, `booking-service`, `payment-service`, `notification-service`, `admin-service` (via Prometheus `/api/v1/targets` + `lastScrape`), `frontend` (via `http_probe` — no nginx exporter deployed), `mysql-db` (via `mysql_ping` — no `mysqld_exporter` deployed).
- **AURA-Ops Dependencies (8 items):** `backend`, `mysql`, `prometheus`, `grafana`, `loki`, `tempo`, `alloy`, `otel-collector` (`UNKNOWN` unless internal URL configured).

---

## 5. Manual Live Verification Procedure (Developer-Controlled)

> **Wait for developer approval before stopping any container.**

Record the exact UTC timestamps for each step (e.g., `payment-service` or `booking-service`):

1. **T1 — Container stop time:** Run `docker stop cinebook-<service>` (or stop in Docker Desktop).
2. **T2 — First failed observation:** Watch `GET /api/v1/services/health/live` → `consecutive_failures == 1`, `last_failure_at`.
3. **T3 — Confirmed `DOWN` time:** Watch `health_status == "DOWN"`, `last_transition_at`, and `open_availability_incidents`.
4. **T4 — Dashboard `DOWN` display time:** Observe System Overview, Service Health, dependency graph node color (Red), and live notification banner without refreshing the browser.
5. **T5 — Container restart time:** Run `docker start cinebook-<service>`.
6. **T6 — Application readiness time:** Observe Spring Boot started / Prometheus target `up`.
7. **T7 — Dashboard `UP` display time:** Observe `RECOVERING` (Blue, 1/2) → `UP` (Green, 2/2) + recovery notification showing observed downtime.

Formulas:
- Failure detection latency = `T3 - T1`
- Dashboard update latency = `T4 - T3`
- End-to-end failure visibility = `T4 - T1`
- Recovery visibility latency = `T7 - T6`
