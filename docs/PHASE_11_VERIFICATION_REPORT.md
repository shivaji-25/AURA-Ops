# AURA-Ops — Phase 11 Verification Report (`PHASE_11_VERIFICATION_REPORT.md`)

> **Date:** 2026-12-25  
> **Dataset:** `experiments/results/RUN-A6592069.json` & `experiments/results/RUN-A6592069.csv`  
> **Safety Status:** Zero destructive faults, zero `MyCineBook/` mutations, zero Docker socket access, zero second Docker stack spawned.

---

## 1. Phase 10 Final Verification & Host Capacity

- **Frontend Production Build (`task-1557`):** `vite build` **PASSED** (`2,872` modules, `26.86s`, exit code `0`).
- **Docker Stack:** `15/15` containers `Up` (`~3,318 MiB` total within `7.602 GiB` WSL2 cap).
- **Host Resources:** `15.69 GB` total RAM, **`0.09 GB` free RAM** at discovery, `12` logical CPUs, `67.04 GB` free disk.
- **Architectural Safety Decision:** Because only `~90 MB` RAM was free, spawning a second full 15-container stack would risk OOM thrashing. Only `F01` ran live (read-only); `F02`–`F12` were safely isolated as `FIXTURE_BASED` or `SIMULATED`.

---

## 2. Controlled Experiment Results (`RUN-A6592069`)

| ID | Classification | Target | Key Observation | Behavioral | Remediation / Simulation |
| :-: | :--- | :--- | :--- | :---: | :--- |
| **`F01`** | **`LIVE_ISOLATED`** | `catalog-service` | `5` GETs, `0` errors, `324.67 ms` avg, `0` FP | **`PASSED`** (`INV-06`) | — |
| `F02` | `FIXTURE_BASED` | `catalog-service` | `process_cpu_usage`: TH=`True`, Z=`True` (`3.1024`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_RESOURCE_ADJUSTMENT:ESCALATION_REQUIRED` |
| `F03` | `FIXTURE_BASED` | `booking-service` | `jvm_heap_used_bytes`: TH=`None`, Z=`True` (`3.531`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_SERVICE_RESTART:APPROVAL_REQUIRED` |
| `F04` | `SIMULATED` | `booking-service` | Simulated outage | `INSUFFICIENT_EVIDENCE` | `VERIFIED_SUCCESS` (`SIMULATION_ONLY`) |
| `F05` | `FIXTURE_BASED` | `catalog-service` | `http_latency_p95`: TH=`True`, Z=`True` (`3.6181`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_TRAFFIC_ISOLATION:ESCALATION_REQUIRED` |
| `F06` | `FIXTURE_BASED` | `booking-service` | `db_pool_utilization`: TH=`True`, Z=`True` (`3.2454`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_CONNECTION_RECOVERY:ESCALATION_REQUIRED` |
| `F07` | `FIXTURE_BASED` | `mysql-db` | `http_latency_p95`: TH=`False`, Z=`True` (`3.5333`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_CONNECTION_RECOVERY:ESCALATION_REQUIRED` |
| `F08` | `FIXTURE_BASED` | `catalog-service` | `http_latency_p95`: TH=`True`, Z=`True` (`3.3139`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_TRAFFIC_ISOLATION:ESCALATION_REQUIRED` |
| `F09` | `FIXTURE_BASED` | `payment-service` | `http_error_ratio`: TH=`True`, Z=`True` (`3.6881`) | `INSUFFICIENT_EVIDENCE` | `SIMULATE_SERVICE_RESTART:APPROVAL_REQUIRED` |
| `F10` | `FIXTURE_BASED` | `api-gateway` | `HTTP 200` + `NORMAL` infra → `BEHAVIORAL_ANOMALY` | **`FAILED`** | `ESCALATED` |
| `F11` | `FIXTURE_BASED` | `booking-service` | `HTTP 200` + `NORMAL` infra → `BEHAVIORAL_ANOMALY` | **`FAILED`** | `ESCALATED` |
| `F12` | `SIMULATED` | `catalog-service` | `PRIOR_BASED` + `EXPERT_PRIOR` → `ΔH = 1.967523` bits | `INSUFFICIENT_EVIDENCE` | — |

---

## 3. Honest Research Limitations

- `F02`–`F12` are synthetic `FIXTURE_BASED` / `SIMULATED` runs — they **do not** prove real-world fault detection accuracy, calibrated probabilities, or real MTTR improvement.
- Live evaluation of `INV-01`–`INV-05`, `INV-07`, `INV-10`, and `INV-11` still awaits developer approval of [READ_ONLY_EVIDENCE_ACCESS_PLAN.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/READ_ONLY_EVIDENCE_ACCESS_PLAN.md).
- Ready for **Phase 12 (Comparative Evaluation & Paper Analysis)** using `RUN-A6592069.json`/`.csv` once `task-1561` confirms all 61 backend tests green.
