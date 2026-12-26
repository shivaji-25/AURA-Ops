# AURA-Ops — Behavioral Invariant Scheduler (`INVARIANT_SCHEDULER.md`)

> **Phase:** Phase 12C (`12C-04`)  
> **Implementation:** [invariant_scheduler.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/services/invariant_scheduler.py)  
> **API Route:** `GET /api/v1/invariants/scheduler/status` (`VIEWER+`)

---

## 1. Design & Lifecycle

`InvariantScheduler` is a lightweight, modular asyncio background scheduler embedded into FastAPI's `lifespan` in [main.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/main.py). No Redis/Celery broker is required.

### Configuration ([config.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/backend/app/core/config.py))

| Env Variable | Default | Bounds | Purpose |
| :--- | :---: | :---: | :--- |
| `INVARIANT_SCHEDULER_ENABLED` | `false` | bool | Laptop-friendly opt-in toggle |
| `INVARIANT_SCHEDULER_INTERVAL_SEC` | `300` | `30–3600` | Base interval between sweeps |
| `INVARIANT_SCHEDULER_TIMEOUT_SEC` | `30.0` | `5.0–120.0` | Hard per-cycle timeout via `asyncio.wait_for` |
| `INVARIANT_COOLDOWN_SEC` | `300` | `30–3600` | Incident/anomaly deduplication cooldown |
| `INVARIANT_GATEWAY_URL` | `http://localhost:8080` | URL | Read-only gateway base URL for `INV-06/08/09` |

---

## 2. Safety Guarantees

- **Overlap Prevention (In-Process):** Non-blocking `asyncio.Lock` skips concurrent triggers (`status="SKIPPED"`, `skipped_reason="OVERLAP_LOCKED"`).
- **Cross-Process Safety:** MySQL advisory lock `GET_LOCK('aura_ops_invariant_scheduler', 0)` / `RELEASE_LOCK(...)` prevents duplicate sweeps across multiple `uvicorn` workers or OS processes (`skipped_reason="CROSS_PROCESS_LOCK_BUSY"`). Graceful no-op on SQLite unit tests.
- **Bounded Execution:** Each cycle runs in a worker thread under `asyncio.wait_for(..., timeout=timeout_sec)`.
- **No Infinite Retry Loops:** Consecutive failures apply bounded exponential backoff (`min(4, 2 ** consecutive_errors) * interval_sec`) and automatically pause the scheduler once `max_consecutive_errors` (default `5`) is reached (`paused_due_to_errors=True`).
- **Graceful Shutdown:** Stops cleanly via `stop_event` + task cancellation inside FastAPI `lifespan` teardown.
- **Bounded History:** Retains the latest `25` cycle summaries in memory (`deque(maxlen=25)`), exposed via `GET /api/v1/invariants/scheduler/status`.
- **Audit Logging:** Each completed cycle records `INVARIANT_SCHEDULER_CYCLE` (`outcome="SUCCESS"`, compact metadata counts) into the tamper-evident `audit_events` hash chain.
- **False-Incident Guard:** `INSUFFICIENT_EVIDENCE` evaluations never create failure incidents or anomalies.
