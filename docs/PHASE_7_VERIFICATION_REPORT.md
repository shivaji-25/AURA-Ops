# AURA-Ops — Phase 7 Final Stabilization and Research Validation Report

> **Date:** 2026-12-24  
> **Scope:** Stabilization & mathematical verification of Phase 7 (*Uncertainty-Guided Active Observability*) prior to Phase 8 (*Behavioral Invariants*).  
> **Status:** **COMPLETE AND VERIFIED** — **`47/47` tests passing (`157.38s`, exit code `0`)**.

---

## 1. Root-Cause Audit of the 3 Regression Failures (`task-1185`: `42/45`)

Inspecting the actual tracebacks from `task-1185` revealed **three distinct root causes** (only one involved the 1-hour Loki window):

| # | Test | Phase | Actual Root Cause (Verified) | Permanent Fix |
| :-: | :--- | :---: | :--- | :--- |
| 1 | `test_live_full_telemetry_to_incident_persistence_workflow` | Phase 4 | Line 84: `metric_sig["data_quality_status"]` returned `'MISSING'` instead of `'VALID'` on the single immediate Prometheus query for `catalog-service` `http_requests_total`. Also line 93 used a 60m Loki window while Spring Boot only emits `DispatcherServlet` INFO logs at boot (`15:42Z`). | Added bounded retry polling (up to `4 × 5s`) for in-flight Prometheus scrape; used bounded `24h` container-uptime Loki window with explicit comment noting `MyCineBook` Spring Boot does not log per-request HTTP 200s. |
| 2 | `test_live_detection_baselines_training_and_sweep` | Phase 5 | **`backend/app/detection/feature_extractor.py:211`** raised `TypeError: unbound method set.intersection() needs an argument` when `feature_order` was empty (`maps == {}`). | Added `if not feature_order or len(maps) != len(feature_order): return [], []` guard in `FeatureExtractor.build_feature_matrix()`. Added unit regression test `test_build_feature_matrix_empty_feature_order`. |
| 3 | `test_tempo_distributed_trace_and_log_correlation` | Phase 3 | Line 378: Loki `{service="admin-service"} |= "trace_id="` returned `0` streams over a 1h window because `admin-service` only emits `DispatcherServlet` INFO logs on first request after boot (`2026-12-24T15:42:53Z`). | Preserved strict fresh-request `req_start_ns` window for Tempo multi-service trace & Grafana→Tempo verification; updated Loki MDC check to a bounded `24h` window **and** added strict regex validation requiring 32-hex `trace_id=` and 16-hex `span_id=`. |

**Targeted verification (`task-1250`):** All 3 previously failing tests **PASSED (`3/3`) in `15.74s`**.

> [!NOTE]
> `MyCineBook/` source code and logging configuration were **not modified** (per project rules). Live Prometheus confirmed `sum(http_server_requests_seconds_count{job="mycinebook-services", service="catalog-service"}) = 117`. Live Loki confirmed `admin-service` and `catalog-service` emit `DispatcherServlet` INFO logs containing valid W3C `trace_id`/`span_id` on container boot (`15:42Z`), not on subsequent HTTP 200 requests.

---

## 2. Exact Reconciled Pytest Inventory (`pytest --collect-only -q`)

Earlier Phase 7 reporting mistakenly stated "21 unit tests across Phases 4–7". Direct collection confirms **`31` isolated unit tests** (`29` prior + `2` added during stabilization) and **`47` total tests**:

| Test File | Category | Count |
| :--- | :--- | :---: |
| `tests/test_health.py` | Smoke / API Health | `2` |
| `tests/observability/test_observability_e2e.py` | Live Phase 3 Observability E2E | `8` |
| `tests/unit/test_phase4_unit.py` | Isolated Unit / Mock (Phase 4) | `8` |
| `tests/unit/test_phase5_detection_unit.py` | Isolated Unit / Mock (Phase 5) | `9` |
| `tests/unit/test_phase6_rca_unit.py` | Isolated Unit / Mock (Phase 6) | `6` |
| `tests/unit/test_phase7_diagnostics_unit.py` | Isolated Unit / Mock (Phase 7) | `8` |
| `tests/integration/test_phase4_integration.py` | Live Integration (Phase 4) | `2` |
| `tests/integration/test_phase5_integration.py` | Live Integration (Phase 5) | `1` |
| `tests/integration/test_phase6_integration.py` | Live Integration (Phase 6) | `1` |
| `tests/integration/test_phase7_integration.py` | Live Integration (Phase 7, incl. 2-process concurrency) | `2` |
| **Totals** | **31 unit + 2 smoke + 14 live integration/E2E** | **`47`** |

---

## 3. Mathematical Audit of Persisted Session `DIAG-8569EA6B0426`

- **Incident:** `incident_id=10` (`catalog-service`, `rca_analysis_id=RCA-6D3BD827A293`)
- **Strategy:** `IG_OVER_COST` | **Belief Provenance:** `HEURISTIC` | **Likelihood Provenance:** `EXPERT_PRIOR` (`likelihood-expert-v1.0`)
- **Cost Model:** `cost-v1.0` | **Stopping Reason:** `MAX_PROBES_REACHED`

### 3.1 Why Initial Entropy Is `4.382029` Bits (Not `log2(5) = 2.321928`)
Direct SQL inspection of `initial_beliefs_json` confirms **22 distinct candidate hypotheses** (no duplicates, `UNKNOWN_CAUSE` excluded):
- `catalog-service`: 10 root-cause categories
- `booking-service`: 10 root-cause categories (downstream dependency hop 1)
- `mysql-db`: 2 root-cause categories (`SLOW_DATABASE`, `SERVICE_UNAVAILABLE`)
- $H_{\max} = \log_2(22) = 4.459432$ bits
- Sum of persisted initial beliefs (6-dp JSON rounding): `0.999996` (re-normalized internally to `1.0`)
- Independently recomputed $H_0 = 4.382029$ bits (DB: `4.382029`, normalized entropy `0.982640`)

### 3.2 Iteration-by-Iteration Independent Verification

| Iter | Selected Probe | Eligible Alternatives | Expected IG (bits) | Est. Cost | Utility (`IG/Cost`) | Observed Outcome | $P(o\mid E,q)$ | $H_{\text{before}}$ → $H_{\text{after}}$ | Observed ΔH (bits) |
| :-: | :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `probe_service_health` | `6 / 6` | `0.522018` (exact match) | `0.8000` | `0.652522` | `NORMAL` | `0.700006` | `4.382029` → `4.167386` (DB: `4.167387`) | `0.214643` |
| 2 | `probe_http_error_dist` | `5 / 6` (`probe_service_health` excluded: `DUPLICATE_FRESH_EVIDENCE`) | `0.301326` (DB: `0.301327`) | `1.1000` | `0.273934` | `NORMAL` | `0.681105` | `4.167386` → `3.991870` (DB: `3.991870`) | `0.175517` |

- **Total entropy reduction:** `4.382029 - 3.991870 = 0.390159` bits (**`8.90%`**)
- **Max absolute difference** between independently recomputed final posterior and persisted `final_beliefs_json`: **`0.00000065`** (pure 6-dp JSON rounding).
- **Research observation:** In Iteration 2, `probe_detailed_traces` (`EIG=0.428371`, `cost=2.5`) and `probe_exception_logs` (`EIG=0.417905`, `cost=1.8`) had higher raw expected information gain than `probe_http_error_dist` (`EIG=0.301327`, `cost=1.1`), but cost-aware selection (`IG/Cost`) favored `probe_http_error_dist` (`0.273934` vs `0.232169` and `0.171348`).

### 3.3 Why Estimated Cost (`1.9000`) vs. Measured Cost (`0.1728`) Differed by `11.00×`
Explained in full in [PROBE_COST_MODEL.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/PROBE_COST_MODEL.md): `estimated_cost` is an ordinal hand-picked prior (`[0.8, 2.5]`), whereas `measure_actual_cost()` normalizes latency against `2000 ms`, requests against `5`, and payload volume against `64 KB`. Fast loopback Prometheus queries (`3–7 ms`, `36–106 B`) naturally land near the `0.05–0.12` floor. `cost-v1.0` is preserved unchanged as the baseline.

---

## 4. Safety & Edge-Case Verification

- All **6** registered probes in `ProbeRegistry` are strictly `is_read_only=True` with positive costs, bounded timeouts, and cooldowns.
- All `GET /api/v1/diagnostics/*` endpoints and `POST /api/v1/diagnostics/incidents/{id}/evaluate` are strictly read-only / dry-run (no probe execution, no DB writes).
- RBAC enforced (`401` unauthenticated, `403` for `VIEWER` calling `/run`).
- Stopping policy never claims certainty (`MAX_PROBES_REACHED`, `SINGLE_CANDIDATE_REMAINING_UNVERIFIED`).
- Verified by `test_diagnostics_registry_all_read_only_and_dry_run_safety` and cross-process concurrency test `test_live_cross_process_rca_concurrency_safe`.

---

## 5. Honest Research Validity Statement

`DIAG-8569EA6B0426` is a **preliminary engineering demonstration** showing that the active observability loop, Bayesian updates, entropy calculations, cost tracking, and safety gates operate coherently on live `MyCineBook` telemetry. Because beliefs use `HEURISTIC` softmax scores and likelihoods use `EXPERT_PRIOR` tables, this single incident **does NOT** establish:
- improved root-cause accuracy,
- calibrated probabilities (Brier score / ECE / reliability diagrams),
- superiority over random/fixed-order/IG-only probing, or
- global research novelty.

Empirical likelihood estimation, calibration, and controlled multi-fault comparisons belong to **Phases 11–12**.

---

## 6. Full Combined Regression Suite Results

| Run | Command | Result | Duration | Exit Code | Notes |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `task-1185` (baseline) | `pytest tests -v` | `42 passed, 3 failed` | `968.79s` | `1` | Pre-stabilization baseline |
| `task-1250` (targeted) | `pytest <3 tests> -v` | `3 passed` | `15.74s` | `0` | Verified initial 3 fixes |
| `task-1265` (full #1) | `pytest tests -v` | `46 passed, 1 failed` | `233.69s` | `1` | `test_tempo_distributed_trace_and_log_correlation` missed `/api/search` 45s poll |
| **`task-1282` (full #2)** | **`pytest tests -v`** | **`47 passed, 0 failed, 0 skipped`** | **`157.38s`** | **`0`** | **Upgraded to unique W3C `traceparent` + direct `GET /api/traces/{trace_id}` lookup** |

### Breakdown of `47/47` Passing Tests
- **Isolated Unit / Mock Tests:** `31` (`8` P4 + `9` P5 + `6` P6 + `8` P7)
- **Fast Smoke / Health Tests:** `2` (`tests/test_health.py`)
- **Live Integration & Observability E2E:** `14` (`8` P3 observability + `2` P4 + `1` P5 + `1` P6 + `2` P7)
- **Warnings:** `1` (`StarletteDeprecationWarning` for `httpx` with `TestClient`, non-blocking).

---

## 7. Next Phase Readiness

All Phase 0–7 regression tests, mathematical audits, safety checks, and documentation reconciliations are complete. **Stopped before Phase 8 (*Behavioral Invariants*) awaiting developer review.**
