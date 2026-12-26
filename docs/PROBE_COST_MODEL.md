# AURA-Ops — Diagnostic Probe Cost Model (`PROBE_COST_MODEL.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/diagnostics/cost_estimator.py` (`cost-v1.0`)

## 1. Estimated vs. Measured Cost Formulas

`cost-v1.0` deliberately preserves two distinct quantities:

1. **Estimated cost (`probe_registry.py`):** Hand-picked, unitless, strictly positive **ordinal prior** used at decision time inside `Utility(q) = IG(q) / Cost(q)`:
   - `probe_service_health`: `0.8`
   - `probe_http_error_dist`: `1.1`
   - `probe_hikari_pool`: `1.2`
   - `probe_jvm_resources`: `1.3`
   - `probe_exception_logs`: `1.8`
   - `probe_detailed_traces`: `2.5`

2. **Measured cost (`cost_estimator.py`):** Post-execution **resource-normalized cost** persisted in `aura_ops.probe_executions.measured_cost`:

$$\text{Cost}_{\text{measured}} = \max\!\left(0.05,\; 0.45\frac{\text{latency\_ms}}{2000} + 0.25\frac{\text{requests}}{5} + 0.20\frac{\text{volume\_kb}}{64} + 0.10\cdot\text{impact}\right)$$

## 2. Explaining the Observed ~11× Scale Discrepancy (`DIAG-8569EA6B0426`)

| Probe | Estimated (Prior) | Measured (`cost-v1.0`) | Ratio (`est / meas`) | Latency | Volume |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `probe_service_health` | `0.8000` | `0.0608` | `13.16×` | `3.00 ms` | `36 B` |
| `probe_http_error_dist` | `1.1000` | `0.1120` | `9.82×` | `7.44 ms` | `106 B` |
| **Total** | **`1.9000`** | **`0.1728`** | **`11.00×`** | `10.44 ms` | `142 B` |

**Why this happens:** Estimated costs live on a hand-picked relative scale (`[0.8, 2.5]`), whereas `measure_actual_cost()` normalizes against `ref_latency_ms=2000`, `ref_requests=5`, `ref_volume_kb=64`, and `service_impact_score=0.1`. Fast loopback Prometheus queries (`3–7 ms`, `<1 KB`) therefore score near the `0.05–0.12` floor.

**Validity & Baseline Policy:**
- Ranking probes *within the same iteration* using `estimated_cost` is internally consistent as an ordinal prior.
- **`estimated_cost` and `measured_cost` are NOT directly comparable in absolute units** and should not be subtracted or interpreted as prediction error without calibration.
- `cost-v1.0` is preserved unchanged as the reproducible baseline. Future empirical cost calibration (Phase 11/12) should fit `estimated_cost` against measured latency/volume/impact using real multi-fault workloads.
