# AURA-Ops — Controlled Fault Scenarios (`FAULT_SCENARIOS.md`)

> **Catalog Sources:** [phase12d_inputs.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/scenarios/phase12d_inputs.py) (label-free runtime inputs) + [telemetry_fixtures.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/fixtures/telemetry_fixtures.py) (raw Prom/Loki/Tempo/Invariant payloads) + [labels.py](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/config/labels.py) (post-hoc-only labels).  
> **Safety Policy:** Zero destructive actions, zero host OOM/CPU stress while `FreeRAM_GB < 2.0`, zero real email/Razorpay/Azure calls, zero `cinebook_*` writes.

---

## `F01`–`F12` Specification Matrix

| ID | Target Service | Mode (`2026-12-26`) | Ground Truth (Post-Hoc Only) | Max Duration / Limits | Expected Telemetry | Abort & Cleanup | Restoration Check |
| :-: | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`F01`** | `catalog-service` | **`LIVE_DEVELOPMENT`** | `NORMAL_BASELINE` | `30s`, `8` warm-up + `24` steady GETs (`32` total) | Healthy latency, `0` 5xx, `0` false alerts, `INV-06=404` | Abort 5xx `>20%` or `>30s`; read-only | `15/15` Docker, `/health` `200`, `INV-06=404` |
| **`F02`** | `catalog-service` | `TELEMETRY_REPLAY` | `CPU_SATURATION` | `60s`, replay | `process_cpu_usage` spike `0.93–0.96` | Abort if host stress spawned; discard fixture | Dev stack untouched |
| **`F03`** | `booking-service` | `TELEMETRY_REPLAY` | `MEMORY_PRESSURE` | `60s`, replay | `jvm_heap_used_bytes` `640–710 MB` | Abort host free RAM `<256 MB`; discard fixture | Dev stack untouched |
| **`F04`** | `booking-service` | `SIMULATED` | `SERVICE_UNAVAILABLE` | `60s`, `SIMULATION_ONLY` | `service_up=0`, connection-refused log | Abort real container mutation; verify `UP` | `15/15` Docker |
| **`F05`** | `catalog-service` | `TELEMETRY_REPLAY` | `DOWNSTREAM_LATENCY` | `60s`, replay | `http_latency_p95` `1.85–2.15s`, slow 2-service trace | Timeout guard; discard fixture | Dev stack untouched |
| **`F06`** | `booking-service` | `TELEMETRY_REPLAY` | `DB_POOL_EXHAUSTION` | `60s`, replay | HikariCP `9–10/10`, `HikariPool` timeout log | Zero dev DB touch; discard fixture | `cinebook-mysql` healthy |
| **`F07`** | `mysql-db` | `TELEMETRY_REPLAY` | `SLOW_DATABASE` | `60s`, replay | SQL span `1,350 ms`, `SQLException` log (no MySQL exporter) | Zero real locks; discard fixture | `cinebook-mysql` healthy |
| **`F08`** | `catalog-service` | `TELEMETRY_REPLAY` | `DEPENDENCY_FAILURE` | `60s`, replay | `RestClientException 503` log, error trace spans | Timeout guard; discard fixture | Dev stack untouched |
| **`F09`** | `payment-service` | `TELEMETRY_REPLAY` | `APP_EXCEPTION` | `60s`, replay | `http_error_rate` `0.36–0.44/s`, `NPE`/HTTP 500 log | Zero Razorpay calls; discard fixture | Dev stack untouched |
| **`F10`** | `api-gateway` | `FIXTURE_BASED` | `AUTHORIZATION_POLICY_BYPASS` | `60s`, fixture | HTTP `200` + `NORMAL` infra + `INV-06` violated | Never weaken live filter; live `INV-06=404` separate | `INV-06` returns `404` |
| **`F11`** | `booking-service` | `FIXTURE_BASED` | `DATA_CONSISTENCY_VIOLATION` | `60s`, fixture | HTTP `200` + `NORMAL` infra + `INV-01` missing booking | Zero `cinebook_*` writes; RO SQL not run | Zero DB mutation |
| **`F12`** | `catalog-service` | `SIMULATED` | `DB_POOL_EXHAUSTION` | `60s`, `EXPERT_PRIOR` | Ambiguous flat metrics, zero logs/traces; active probes | Belief normalization check; pure in-memory | Dev stack untouched |

> **Why `F02–F12` are Replay/Fixture/Simulated on this laptop:** Host free RAM measured **`0.65 GB`** (`< 2.0 GB` pre-flight threshold in [EXPERIMENT_SAFETY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_SAFETY.md)), and pending `12C-06` RO DB views / `12C-01` loopback hardening remain unapproved. Minimal isolated Compose config [docker-compose.isolated-exp.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/compose/docker-compose.isolated-exp.yml) (`mysql-exp:256m` + `catalog-exp:384m` + `gateway-exp:320m`) validated cleanly (`EXP_COMPOSE_RC=0`) for future `FreeRAM_GB >= 2.0` execution.
