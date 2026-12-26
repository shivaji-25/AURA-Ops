# Service Health Performance (`SERVICE_HEALTH_PERFORMANCE.md`)

- **Shared live health snapshot (`GET /api/v1/services/health/live`):** `21–47 ms`, zero upstream queries per connected browser.
- **Single-service live health (`GET /api/v1/services/{id}/health`):** reads cached in-memory snapshot (`< 50 ms`).
- **Grouped summary (`GET /api/v1/services/health/summary`):** `3s` server TTL cache + `ThreadPoolExecutor(max_workers=4)` over grouped PromQL instant queries.
- **Refresh tiers on Service Health page:**
  - Live statuses & notifications: **`3s`** (shared `useLiveHealth` hook — zero duplicate timers!)
  - Grouped service metrics table/cards: **`15s`**
  - Individual service details (7 charts + logs + traces + history): **on selection / time-range change**
- **Prometheus `3s` scrape overhead:** `aura-prometheus` RSS `~49.19 MiB` / `8.25%` CPU; healthy targets scrape in **`0.009s`** (9 ms).
