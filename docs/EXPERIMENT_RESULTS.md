# AURA-Ops — Phase 12D Experiment Results (`EXPERIMENT_RESULTS.md`)

> **Run ID:** `P12D-D6A7A639` | **Date:** `2026-12-26` | **Config:** `exp-phase12d-v1.0` | **Seed:** `42`  
> **Honesty Notice:** Zero fabricated values, zero label leakage, zero tweaking fixtures to force rank `1.0`. Live `F01` (`LIVE_DEVELOPMENT`) is kept strictly separated from `F02–F12` (`TELEMETRY_REPLAY` / `FIXTURE_BASED` / `SIMULATED`).

---

## 1. Live Normal Workload Baseline (`F01`, `LIVE_DEVELOPMENT` — Shared Dev Stack)

Source: [P12D-D6A7A639_live.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_live.json)

| Measurement | Observed Value |
| :--- | :--- |
| Endpoints | `/api/catalog/movies/featured`, `/movies`, `/theaters`, `/theaters/map` |
| Warm-up vs. Steady Requests | **`8` warm-up** / **`24` steady** (`32` total GETs, `8.863s`, **`3.623 req/s`**) |
| Errors / Error Ratio | **`0`** / **`0.0%`** |
| Warm-up Latency (ms) | `min=16.17`, `mean=29.42`, `p50=32.95`, `p95=36.51`, `max=37.48` |
| Steady-State Latency (ms) | `min=15.30`, `mean=25.55`, `p50=26.37`, `p95=32.36`, `max=40.81` |
| Prometheus Snapshot (`catalog-service`) | `cpu=0.003337`, `heap=56,330,120 B`, `threads=45`, `hikaricp=0/10`, `req_rate=0.222222/s`, `err_rate=null`, `p95=20.23 ms` |
| Stabilized Z-score `v1.1` Action | Suppressed idle-to-active spike (`|delta|=0.2156 < min_abs_delta=0.25`, `eff_z=4.31`) |
| Anomalies / False Alerts | **`0` / `0`** (`detection_latency_ms=48.60`) |
| Loki (15m) / Tempo Business Traces | `0` logs / `0` traces *(quiet window; Actuator filtered)* |
| Live `INV-06` Security Check | **`HTTP 404` → `PASSED`** |
| Restoration Check | **`RESTORED_VERIFIED`** |

---

## 2. Controlled Fault Scenarios (`F02–F12`, Non-Live — Real Unmodified Engines)

Source: [P12D-D6A7A639_replay.json](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/results/P12D-D6A7A639_replay.json)

| ID | Mode | Det (n, Dis?) | Predicted Top (`ranker-v1.1`/active) | `rk` (`v1.1` / `v1.0`) | `rk` (Before→After Probe) | `H₀ → H_final` (`ΔH` bits) | Probe(s) (`Est` / `Meas` cost) | `beh` | `SIMULATION_ONLY` Outcome |
| :-: | :---: | :---: | :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **`F02`** | REPLAY | `True` (2, No) | `CPU_SATURATION@catalog-service` | **`1.0` / `1.0`** | `1.0 → 1.0` | `2.4355→2.1355` (`0.3000`) | `probe_service_health` (`0.8` / `0.0603`) | `INSUFF` | `COLLECT_ADDITIONAL_EVIDENCE` (ESC) |
| **`F03`** | REPLAY | `True` (1, No) | `MEMORY_PRESSURE@booking-service` | **`1.0` / `1.0`** | `1.0 → 1.0` | `2.8460→2.5840` (`0.2620`) | `probe_service_health` (`0.8` / `0.0602`) | `INSUFF` | `COLLECT_ADDITIONAL_EVIDENCE` (ESC) |
| **`F04`** | SIM | `True` (3, No) | `APP_EXCEPTION@booking-service` *(miss)* | **`2.5` / `2.5`** | **`2.5 → 1.0`** | `2.7628→1.0172` (`1.7456`) | `probe_service_health` (`0.8` / `0.0602`) | `INSUFF` | `SIMULATE_SERVICE_RESTART` (VER_OK) |
| **`F05`** | REPLAY | `True` (2, No) | `DOWNSTREAM_LATENCY@catalog-service` | **`1.0` / `1.0`** | `1.0 → 1.0` | `2.1386→1.6180` (`0.5206`) | `probe_exception_logs` (`1.8` / `0.0601`) | `INSUFF` | `SIMULATE_TRAFFIC_ISOLATION` (VER_OK) |
| **`F06`** | REPLAY | `True` (4, **Yes**) | `DB_POOL_EXHAUSTION@booking-service` | **`1.0` / `1.0`** | `1.0 → 1.0` | `2.8658→2.6144` (`0.2514`) | `probe_service_health` (`0.8` / `0.0603`) | `INSUFF` | `SIMULATE_CONNECTION_RECOVERY` (VER_OK) |
| **`F07`** | REPLAY | **`False`** (0, No) | `SLOW_DATABASE@booking-service` *(svc miss)* | **`3.0` / `3.0`** | `3.0 → 2.5` | `2.6020→2.2655` (`0.3364`) | `probe_exception_logs` (`1.8` / `0.0601`) | `INSUFF` | `SIMULATE_CONNECTION_RECOVERY` (VER_OK) |
| **`F08`** | REPLAY | `True` (5, No) | `DOWNSTREAM_LATENCY@catalog-service` *(miss)* | **`2.0` / `2.0`** | **`2.0 → 1.0`** | `2.6401→2.3254` (`0.3147`) | `probe_http_error_dist` (`1.1` / `0.1105`) | `INSUFF` | `SIMULATE_TRAFFIC_ISOLATION` (VER_OK) |
| **`F09`** | REPLAY | `True` (3, No) | `APP_EXCEPTION@payment-service` | **`1.0` / `1.0`** | `1.0 → 1.0` | `2.4119→2.1707` (`0.2412`) | `probe_service_health` (`0.8` / `0.0602`) | `INSUFF` | `SIMULATE_SERVICE_RESTART` (VER_OK) |
| **`F10`** | FIXTURE | `False` (0, No) | `AUTHORIZATION_POLICY_BYPASS@api-gateway` | **`1.5` / `4.5`** | **`1.5 → 1.0`** | `2.8113→2.6818` (`0.1295`) | `probe_service_health` (`0.8` / `0.0602`) | **`FAILED`** | `SIMULATE_CONFIGURATION_ROLLBACK` (VER_OK) |
| **`F11`** | FIXTURE | `False` (0, No) | `DATA_CONSISTENCY_VIOLATION@booking-service` | **`1.0` / `5.0`** | `1.0 → 1.0` | `2.8621→2.6030` (`0.2591`) | `probe_service_health` (`0.8` / `0.0602`) | **`FAILED`** | `ESCALATE_TO_OPERATOR` (`CRITICAL`, ESC) |
| **`F12`** | SIM | `False` (0, No) | **`UNKNOWN_CAUSE@catalog-service`** | **`26.5` / `26.5`** | `None → None` | `3.0000→2.5190` (`0.4810`) | `probe_jvm_resources`, `probe_service_health` (`2.1` / `0.1708`) | `INSUFF` | `COLLECT_ADDITIONAL_EVIDENCE` (ESC) |

*Note:* All 3 behavioral probes (`probe_gateway_internal_block`, `probe_booking_reviews`, `probe_showtime_overlap`) were registered (`total_registered_probes=9`) and honestly excluded from IG selection with `exclusion_reason="LIKELIHOOD_UNAVAILABLE"`. All belief distributions carry `HEURISTIC` provenance; likelihood tables carry `EXPERT_PRIOR` provenance. Zero real MTTR values computed.

## 3. Notable Honest Scientific Observations

1. **Behavioral RCA uplift (`ranker-v1.1` vs `ranker-v1.0`):** On HTTP-200 silent failures, adding symptom-only invariant evidence improved `F10` from rank **`4.5 → 1.5`** and `F11` from rank **`5.0 → 1.0`**. *(Fixture-backed proof of mechanism, NOT yet live DB proof.)*
2. **Active probing rank shifts:** On `F04`, `F08`, and `F10`, the selected read-only probe shifted ground truth to rank **`1.0`** under `EXPERT_PRIOR` likelihoods.
3. **Entropy reduction ≠ correct diagnosis (`F12`):** `F12` reduced Shannon entropy by **`0.481026` bits** (`3.0000 → 2.5190`), yet the ground-truth cause remained absent from the top-8 belief scope (tied at rank **`26.5`**) and returned **`UNKNOWN_CAUSE`**.
4. **Exporter gap surfaced honestly (`F07`):** `mysql-db` has no Prometheus exporter, so detection missed (`det=False`) and RCA attributed the slow SQL span to `booking-service` (`SLOW_DATABASE@mysql-db` ranked **`3.0`**).
5. **Detector disagreement preserved (`F06`):** `detector_disagreement=True` recorded cleanly for downstream uncertainty research.
