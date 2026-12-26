# AURA-Ops — Service Health State Machine (`SERVICE_HEALTH_STATE_MACHINE.md`)

> **Implementation:** [realtime_health_monitor.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/realtime_health_monitor.py) (`apply_health_observation`)  
> **Last Updated:** 2026-12-26

---

## 1. States

| State | Color | Meaning |
| :--- | :--- | :--- |
| `UP` | Green (`#22c55e`) | Fresh successful health evidence confirmed |
| `RECOVERING` | Blue (`#38bdf8`) | Returning from `DOWN`; healthy check passed, awaiting confirmation (`consecutive_successes < recovery_threshold`) |
| `DEGRADED` | Amber (`#f59e0b`) | Service reachable, but configured performance thresholds exceeded |
| `DOWN` | Red (`#ef4444`) | Consecutive independent failed checks reached `HEALTH_FAILURE_THRESHOLD` (`2`) |
| `UNKNOWN` | Grey (`#64748b`) | Missing probe/target, stale sample (`> 15s`), or monitoring backend (`Prometheus`) unreachable |

## 2. State Transitions

```mermaid
stateDiagram-v2
    [*] --> UNKNOWN
    UNKNOWN --> UP: Fresh OK check
    UNKNOWN --> DOWN: Consecutive failures >= 2
    UP --> UP: 1st transient failure (1/2, no incident)
    UP --> DOWN: 2nd distinct failure (2/2, create dedup incident)
    UP --> DEGRADED: Threshold breach
    DEGRADED --> UP: Fresh normal check
    UP --> UNKNOWN: Stale sample / Prom unreachable / target missing
    DOWN --> RECOVERING: 1st fresh OK check (1/2)
    RECOVERING --> UP: 2nd distinct OK check (2/2, compute downtime, resolve health incident)
    RECOVERING --> DOWN: Check fails again
```

## 3. Deduplication & Honesty Rules

1. **Same Prometheus sample never counted twice:** `last_sample_at` stores the RFC3339 `lastScrape` timestamp returned by Prometheus `/api/v1/targets`. If `sample_ts <= last_sample_at`, the cycle does **not** increment `consecutive_failures` or `consecutive_successes`.
2. **Stale telemetry never shown as `UP`:** If `(now - last_scrape_at) > HEALTH_STALE_AFTER_SECONDS` (`15s`), `telemetry_freshness` becomes `STALE` and `UP` transitions to `UNKNOWN`.
3. **Prometheus outage ≠ app outage:** If Prometheus `/api/v1/targets` fails, Prometheus-backed services transition to `UNKNOWN` (`telemetry_freshness="UNAVAILABLE"`), **never** `DOWN`. Direct probes (`mysql-db`, `frontend`) continue independently.
4. **Incident deduplication:** Only one open `AUTO_DETECTED` incident per service uses `correlation_window_key = "health:down:<service>"` and respects `HEALTH_INCIDENT_COOLDOWN_SECONDS`. On verified recovery, **only** that matching availability incident is resolved (with `action_performed_by_aura_ops: "NONE"`). Unrelated manual or anomaly incidents are never modified.
5. **MySQL outage resilience:** Failed DB writes do not crash the monitor. Meaningful transitions remain in a bounded in-memory queue (`deque(maxlen=200)`) and reconcile automatically when MySQL connectivity returns.

## 4. Database Persistence & Optional Migration

- **Active runtime (zero DDL required, respects least-privilege `aura_ops_app`):**
  - Updates `services.health_status` and `services.last_seen_at` on meaningful transitions and periodic `60s` heartbeats for `UP` services.
  - Appends immutable `audit_events` rows (`event_type="SERVICE_HEALTH_CHANGED"`) capturing `previous_status`, `new_status`, `health_reason`, `health_source`, `telemetry_freshness`, `downtime_seconds`, `consecutive_failures`, `consecutive_successes`, `last_success_at`, `last_failure_at`.
- **Optional additive migration (not applied — pending DBA/migration user):**
  - [0008_realtime_service_health.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/migrations/versions/0008_realtime_service_health.py) adds 8 nullable/defaulted metadata columns to `services` plus the `service_health_history` table if dedicated SQL history is required later.
