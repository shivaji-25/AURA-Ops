# AURA-Ops — Research Experimental Design & Evaluation Plan

> **Status:** Updated in Phase 12D (`2026-12-26`) — **Tier A zero-leakage replay (`F02–F12`) and bounded read-only `F01` (`LIVE_DEVELOPMENT`) executed via `P12D-D6A7A639`**; see [EXPERIMENT_RESULTS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_RESULTS.md), [FAULT_SCENARIOS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/FAULT_SCENARIOS.md), [EXPERIMENT_DATASET.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/EXPERIMENT_DATASET.md), and [GROUND_TRUTH_VALIDATION.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/GROUND_TRUTH_VALIDATION.md).  
> **Strict Notice:** Zero destructive fault injection and zero real infrastructure recovery have been executed. Live Tier B isolated container faults remain gated on `FreeRAM_GB >= 2.0` and explicit developer approval. Historical `RUN-A6592069` remains excluded from RCA evaluation.

---

## 1. Experimental Objectives

Evaluate each proposed AURA-Ops contribution quantitatively against standard baselines using controlled, repeatable fault scenarios on `MyCineBook/`:

1. **Exp 1 — Anomaly Detection:** Compare lightweight statistical detectors (Z-score, EWMA, static threshold) and optional ML detector (Isolation Forest) on precision, recall, F1, false-alarm rate, and MTTD.
2. **Exp 2 — Root-Cause Identification:** Compare metrics-only, metrics+logs, metrics+logs+traces, and full AURA-Ops on Top-1 / Top-3 accuracy and MRR (Mean Reciprocal Rank).
3. **Exp 3 — Active Observability:** Measure uncertainty reduction ($H$ curve), number of probes, total diagnostic cost $\sum \text{Cost}(q)$, and wall-clock diagnosis time vs. fixed probing and always-on telemetry.
4. **Exp 4 — Behavioral Invariant Detection:** Measure detection rate and lead time on silent semantic failures where HTTP 5xx / CPU metrics appear normal.
5. **Exp 5 — Safe Remediation & Verification:** Measure false-closure prevention, rollback trigger accuracy, recovery verification pass rate, and policy-enforcement rejection rate (using `SIMULATED` mode initially).

---

## 2. Controlled `MyCineBook` Fault Scenarios

All scenarios target verified `MyCineBook` components and are executed only against an isolated **local test database** (never live Razorpay, live SMTP, or production Azure).

| Scenario ID | Target Component | Fault Type | Observable Symptom | Ground-Truth Root Cause | Expected Invariant / Probe Trigger |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F-01** | `booking-service` | Synthetic HTTP latency injection (e.g., proxy/filter delay on `/internal/quote`) | Elevated checkout & `payment-service` latency | `booking-service` latency | Trace/HTTP probe isolates `booking` from `payment` |
| **F-02** | `booking-service` | DB connection pool exhaustion (low test `DB_POOL_SIZE` + concurrent booking burst) | Timeouts/500s on checkout & seat reads | `booking-service` Hikari pool starvation | DB pool/MySQL `processlist` probe |
| **F-03** | `catalog-service` | Simulated outage / stopped `catalog-service` process | `booking-service` returns `503` on quote/confirm; frontend fails | `catalog-service` unavailable | TCP/HTTP probe on `:8082` + dependency graph |
| **F-04** | `payment-service` | Simulated Razorpay upstream timeout / `502` (mock stub) | `create-order` latency/502 while `booking` is healthy | External payment gateway failure | External reachability / mock probe contradicts DB hypothesis |
| **F-05** | `booking-service` / DB | Silent seeded orphan `seat_lock` row (linked to `CANCELLED` booking) | **Metrics & HTTP 200 look normal**; seats appear unbookable | Data consistency fault (orphan lock) | **INV-1** violation catches it silently |
| **F-06** | `catalog-service` → `booking-service` | Baseline contract mismatch (`count` vs `data.count`) | **HTTP 200**; owner never warned of active bookings | Verified baseline bug (`BookingServiceClient.java:41`) | Contract probe / baseline-known tag |
| **F-07** | `payment-service` | Baseline `@Transactional` rollback bug (booking conflict after simulated capture) | Order remains `CREATED` instead of `REFUNDED` | Verified baseline bug (`PaymentService.java:79-140`) | **INV-4** catches state mismatch |
| **F-08** | `booking-service` → `notification-service` | Missing `X-Internal-Api-Key` / SMTP failure (mock stub) | HTTP `200` on booking; silent `401`/mail warning in logs | `notification-service` auth/SMTP failure | Log pattern (`401`/`WARN`) + probe |
| **F-09** | `auth-service` | Simulated auth slowdown / invalid `JWT_SECRET` mismatch in isolated config | Mass `401` across all protected routes | `auth-service` / JWT config drift | Config-integrity boolean probe + multi-service `401` correlation |
| **F-10** | `admin-service` | Fan-out amplification / high concurrent `/api/admin/dashboard` requests | 5× sequential call latency spike across `auth`/`catalog`/`booking` | `admin-service` synchronous fan-out saturation | Topology + endpoint latency probe |
| **F-11** | Simulated remediation fault | Remediation action returns `SUCCESS` while invariant remains broken (test stub) | Target appears `UP` but invariant still `FAIL` | Incomplete / failed recovery | Post-recovery verifier triggers rollback & `ESCALATED` |

> **Baseline-Defect Separation Rule:** Pre-existing defects (`F-06`, `F-07`, `F-08`) must be tagged `BASELINE_KNOWN` in the ground-truth manifest so they are never conflated with newly injected faults.

---

## 3. Baseline Comparisons (8 Required Configurations)

Every fault scenario is replayed under identical workloads and seeds across:

| # | Strategy / Baseline | Metrics | Logs | Traces | Invariants | Diagnostic Probe Policy | Recovery Verification |
| :-: | :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| **B1** | Metrics-only diagnosis | Yes | No | No | No | None | Simulated |
| **B2** | Metrics + logs diagnosis | Yes | Yes | No | No | None | Simulated |
| **B3** | Metrics + logs + traces diagnosis | Yes | Yes | Yes | No | None | Simulated |
| **B4** | Fixed diagnostic probe strategy | Yes | Yes | Opt | Yes | Fixed static order until budget exhausted | Yes |
| **B5** | Always-on additional telemetry | Yes | Full | Full | Yes | All eligible probes executed every incident | Yes |
| **B6** | AURA-Ops without behavioral invariants | Yes | Yes | Opt | **No** | Uncertainty-guided `Utility(q)` | Yes |
| **B7** | AURA-Ops without active observability | Yes | Yes | Opt | Yes | **None** | Yes |
| **B8** | AURA-Ops without progressive recovery verification | Yes | Yes | Opt | Yes | Uncertainty-guided `Utility(q)` | **No** (auto-close on action OK) |
| **Ours** | **Full AURA-Ops** | Yes | Yes | Opt | Yes | Uncertainty-guided `Utility(q)` | **Yes** |

---

## 4. Repeatable Workloads

Implemented later in `experiments/workloads/` (e.g., Python `httpx` async runner or Locust):
- **WL-Normal:** Steady mix — 70% catalog browsing (`/movies`, `/theaters`), 15% seat availability checks (`/booked-seats`), 10% auth login/refresh, 5% simulated checkout quotes.
- **WL-Rush:** Ticket-rush burst targeting a single showtime ID (high contention on `booking-service` and `seat_lock`).
- **WL-AdminMix:** Normal traffic + periodic `/api/admin/dashboard` polls to stress sequential fan-out.
- Every run records: `seed`, `workload_id`, `duration_sec`, `request_rate`, `fault_injection_start_ts`, `fault_injection_end_ts`, and `ground_truth_json`.

---

## 5. Ground-Truth Labeling Protocol

Each experiment run produces an immutable JSON manifest before execution:
```json
{
  "run_id": "exp-F02-ours-seed42",
  "scenario_id": "F-02",
  "strategy": "FULL_AURA_OPS",
  "seed": 42,
  "fault_start_utc": "ISO-8601",
  "fault_end_utc": "ISO-8601",
  "ground_truth_service": "booking-service",
  "ground_truth_cause": "db_pool_exhaustion",
  "is_baseline_known_defect": false,
  "expected_invariants_failed": []
}
```
A separate scoring script compares persisted AURA-Ops records (`anomalies`, `root_cause_candidates`, `probe_executions`, `invariant_evaluations`, `recovery_verifications`) against the manifest.

---

## 6. Evaluation Metrics

| Category | Metric | Formula / Definition |
| :--- | :--- | :--- |
| **Detection** | Precision, Recall, F1 | Standard classification over anomaly windows |
| **Detection** | MTTD (Mean Time to Detect) | `t_first_alert - t_fault_injected` (seconds) |
| **Detection** | False Positive Rate (FPR) | Alerts raised during fault-free warm-up/control windows |
| **RCA** | Top-1 / Top-3 Accuracy | Fraction of runs where ground truth is ranked #1 / in top 3 |
| **RCA** | MRR | $\frac{1}{N} \sum_{r=1}^{N} \frac{1}{\text{rank}_r}$ |
| **Uncertainty** | Brier Score & ECE | Calibration error of $P(C \mid E)$ vs. true labels |
| **Active Obs** | Mean Diagnostic Cost | Average $\sum \text{Cost}(q)$ per incident |
| **Active Obs** | Probe Count & Entropy Reduction | Probes executed and $\Delta H = H_0 - H_{\text{final}}$ |
| **Invariants** | Silent-Failure Detection Rate | Fraction of HTTP-200 silent faults (`F-05..F-08`) caught |
| **Remediation** | False-Closure Rate | Incidents marked `RESOLVED` while fault still active (`B8` vs `Ours`) |
| **Remediation** | Rollback Accuracy & Policy Block Rate | Correct escalations on `F-11`; unsafe requests denied |
| **System Cost** | Host RAM (MB), CPU (%), Telemetry Overhead | Sampled every 5s via `psutil` / Docker stats across profiles |

---

## 7. Experimental Controls & Reproducibility

- **Repetition:** Minimum **5 independent repetitions** (different random seeds) per `(scenario, baseline)` pair; report mean, std dev, and median/IQR.
- **Warm-up & Reset:** Fixed warm-up period (e.g., 60s) before fault injection; clean DB snapshot/reset and service health check between runs so incidents do not bleed across runs.
- **8 GB RAM Execution Rule:** Run **one baseline configuration at a time** under the minimum required Docker Compose profile (`metrics` for B1, `metrics+logging` for B2, `metrics+tracing` for B3, etc.) and record actual host RAM/CPU overhead alongside accuracy metrics.
- **Artifact Storage:** Store raw run manifests, exported CSV summaries, and plot scripts inside `experiments/evaluation/`.

---

## 8. Threats to Validity (Planned Discussion for Research Paper)
- **Internal:** Pre-existing `MyCineBook` bugs (`F-06..F-08`), cold-start JVM jitter, and biased hand-tuned priors $P(O_q \mid C)$ (mitigated by held-out calibration splits and explicit `BASELINE_KNOWN` tagging).
- **External:** Single-laptop local Docker/native topology differs from multi-node Kubernetes clusters.
- **Construct:** Simulated recovery actions validate workflow/verification safety rather than production failure modes of live restarts.
