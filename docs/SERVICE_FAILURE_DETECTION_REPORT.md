# AURA-Ops — Service Failure Detection Report (`SERVICE_FAILURE_DETECTION_REPORT.md`)

> **Status:** Automated tests verified; live manual Docker stop/start timing pending developer approval.  
> **Last Updated:** 2026-12-26

---

## 1. Root Cause Summary

Before implementation:
- `services.health_status` in MySQL remained frozen at backend startup (`payment-service` showed `UP` in MySQL with `last_seen_at=2026-12-26 10:08:23.504Z` while live Prometheus `/api/v1/targets` already reported `payment-service` as **`down`** due to `context deadline exceeded`).
- `mycinebook-services` scraped every `15s` (timeout `5s`), adding up to `20s` delay before Prometheus reflected a stopped target.
- `App.jsx` polled everything every `30s` and `OverviewPage` read the static MySQL `services` table.

## 2. Implemented Detection Pipeline

- **Prometheus hot-reloaded** (`POST /-/reload`, zero Docker restart): `mycinebook-services` now scrapes at **`3s` interval / `2s` timeout**; `prometheus` self-scrape remains at `15s`.
- **Backend `RealtimeHealthMonitor`** runs every **`3.0s`** (non-overlapping `asyncio.Lock`), making **1** `GET /api/v1/targets` call per cycle (zero Loki/Tempo queries, zero per-browser Prometheus fan-out).
- **Expected failure confirmation timing (design budget):**
  - 1st failed scrape: `0–3s` + `2s` timeout = `2–5s`
  - 2nd distinct failed scrape: `+3s` = **`~5–8s`** (matches target 5–10s window!)
  - Dashboard visibility after `DOWN`: `0–3s` (lightweight `useLiveHealth` poll of cached snapshot)
  - Expected recovery visibility: 2 distinct healthy scrapes = **`~3–6s`** after application readiness.

## 3. Actual Measured Live Observations (No Synthetic Fault Injection)

*Note: No healthy containers were stopped without developer approval. Actual `T1–T7` timings below are left blank until developer-approved manual stop/start verification.*

| Metric | Value | Notes |
| :--- | :--- | :--- |
| T1 — Container stop time | *Pending manual approval* | |
| T2 — First failed health observation | *Pending manual approval* | |
| T3 — Confirmed `DOWN` time | *Pending manual approval* | |
| T4 — Dashboard `DOWN` display time | *Pending manual approval* | |
| T5 — Container restart time | *Pending manual approval* | |
| T6 — Application readiness time | *Pending manual approval* | |
| T7 — Dashboard `UP` display time | *Pending manual approval* | |
| Failure detection latency (`T3 - T1`) | *Pending* | Expected `~5–8s` |
| Dashboard update latency (`T4 - T3`) | *Pending* | Expected `<= 3s` |
| End-to-end failure visibility (`T4 - T1`) | *Pending* | Expected `~5–11s` |
| Recovery visibility latency (`T7 - T6`) | *Pending* | Expected `~3–9s` |

*(Live pre-existing state observed during verification: `payment-service` was already returning `context deadline exceeded` on `:9091` and was automatically detected as `DOWN` by the new monitor and synced to MySQL — see live verification output below.)*

## 4. Automated Test Coverage (`test_realtime_health_monitor.py` & `app.test.jsx`)

All 20 required scenarios are covered deterministically via mocks and SQLite/Vitest without disrupting live services:
- All healthy, `api-gateway` down, `booking-service` down, `payment-service` down
- Single transient failure (no `DOWN`, no incident) + duplicate sample timestamp ignored
- Two distinct consecutive failures → `DOWN` + single deduplicated `AUTO_DETECTED` incident
- Service recovery (`RECOVERING` → `UP`), observed downtime calculation, matching incident resolved while unrelated manual incident stays `OPEN`
- Slow/degraded service (`DEGRADED`)
- Prometheus unavailable (`UNKNOWN`/`UNAVAILABLE`, never false `DOWN`, direct probes remain accurate)
- MySQL unavailable (graceful degradation, bounded pending queue, reconciles when restored)
- Stale telemetry (`UNKNOWN`/`STALE`) and missing scrape target (`UNKNOWN`/`MISSING`)
- Health monitor restart rehydration from DB
- 10 concurrent API clients reading `/api/v1/services/health/live` with **0** extra Prometheus queries
- Scheduler non-overlap (`asyncio.Lock`)
- Impact map (`api-gateway` `DOWN` → `frontend` marked `POTENTIAL_IMPACT`, healthy independent services untouched)
- Frontend deduplicated live notifications, `LIVE 3s` badge, dependency graph impact rendering, and immediate halt on `401`
