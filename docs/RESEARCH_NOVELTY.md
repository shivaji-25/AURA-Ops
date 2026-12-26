# AURA-Ops — Research Novelty & Methodology

> **Important Academic Honesty Disclaimer:** This document specifies **proposed** research contributions and mathematical formulations. **Global research novelty is NOT claimed here** and requires a formal literature review (e.g., comparisons against prior active-diagnosis, Bayesian troubleshooting, and self-healing AIOps papers) plus empirical evaluation on `MyCineBook/` in later phases. No experiments have been run and no results exist yet.

---

## 1. Contribution 1: Uncertainty-Guided Active Observability

### 1.1 Problem Motivation
Always-on maximum telemetry (deep DB locking queries, verbose DEBUG logging, 100% distributed tracing) imposes high CPU/memory overhead on resource-constrained cloud nodes and local 8 GB development environments. Conversely, lightweight baseline monitoring frequently leaves multiple candidate root causes plausible. AURA-Ops treats additional read-only diagnostics as **active information-gathering actions** selected greedily by expected uncertainty reduction per unit cost.

### 1.2 Mathematical Formulation

Let:
- $C = \{c_1, c_2, \dots, c_k\}$ be the finite set of candidate root-cause hypotheses for an incident (e.g., `booking-service DB pool exhaustion`, `payment-service downstream timeout`, `catalog-service N+1 saturation`, `auth-service SMTP failure`, `UNKNOWN_OTHER`).
- $E$ be the evidence collected so far (metrics, logs, traces, invariants, and prior probe results).
- $P(c_i \mid E)$ be the current posterior probability distribution over candidates, with $\sum_{i=1}^{k} P(c_i \mid E) = 1$.
- $Q$ be the finite registry of eligible, read-only, allowlisted diagnostic probes not yet executed for the current incident (or cooldown-eligible).
- $O_q = \{o_1, \dots, o_m\}$ be the discrete outcome space of probe $q$ (e.g., `{OK, DEGRADED, FAIL, TIMEOUT_UNREACHABLE}`).
- $\text{Cost}(q) > 0$ be the normalized diagnostic cost of probe $q$ (weighted combination of latency, target CPU/DB load, and memory/network footprint).

#### Current Uncertainty (Shannon Entropy)
$$H(C \mid E) = -\sum_{i=1}^{k} P(c_i \mid E) \log_2 P(c_i \mid E)$$
(with convention $0 \log_2 0 = 0$; $H(C \mid E) \in [0, \log_2 k]$).

#### Predictive Outcome Probability & Posterior Update
$$P(O_q = o \mid E) = \sum_{i=1}^{k} P(O_q = o \mid c_i) \, P(c_i \mid E)$$

$$P(c_i \mid E, O_q = o) = \frac{P(O_q = o \mid c_i) \, P(c_i \mid E)}{P(O_q = o \mid E)}$$

#### Expected Posterior Entropy
$$\mathbb{E}\big[H(C \mid E, q)\big] = \sum_{o \in O_q} P(O_q = o \mid E) \, H(C \mid E, O_q = o)$$

#### Expected Information Gain & Probe Utility
$$\text{IG}(q; C \mid E) = H(C \mid E) - \mathbb{E}\big[H(C \mid E, q)\big]$$

$$\text{Utility}(q) = \frac{H(C \mid E) - \mathbb{E}\big[H(C \mid E, q)\big]}{\text{Cost}(q)}$$

The selector chooses:
$$q^* = \arg\max_{q \in Q_{\text{eligible}}} \text{Utility}(q)$$

### 1.3 Cost Model $\text{Cost}(q)$
$$\text{Cost}(q) = w_{\text{lat}} \cdot \tilde{t}_q + w_{\text{load}} \cdot \tilde{\ell}_q + w_{\text{risk}} \cdot \tilde{r}_q + \epsilon$$
where $\tilde{t}_q \in [0, 1]$ is normalized expected runtime, $\tilde{\ell}_q \in [0, 1]$ is target resource overhead (e.g., TCP check < HTTP GET < MySQL `innodb_trx` query), $\tilde{r}_q \in [0, 1]$ is read-only operational sensitivity, and $\epsilon > 0$ prevents division by zero.

### 1.4 Initial Estimation & Post-Experiment Calibration
- **Initial stage (Cold start / Phase 3):**
  - Prior $P(C \mid E_0)$ derived via temperature-scaled softmax over interpretable RCA evidence scores: $P(c_i \mid E_0) = \frac{\exp(s_i / T)}{\sum_j \exp(s_j / T)}$.
  - Likelihood matrix $P(O_q = o \mid c_i)$ seeded from domain knowledge of `MyCineBook` dependencies (using Laplace smoothing $\alpha > 0$ so no outcome gets exact zero probability).
- **Calibration stage (Phase 4/5 experimental data):**
  - Collect empirical counts $(c_{\text{true}}, o_q)$ across repeated controlled fault-injection runs (train/test split by seed/run).
  - Estimate smoothed empirical likelihoods $\hat{P}(O_q = o \mid c_i) = \frac{N(c_i, o) + \alpha}{N(c_i) + \alpha |O_q|}$.
  - Tune softmax temperature $T$ via Negative Log-Likelihood (NLL) minimization and report calibration quality using **Brier Score** and **Expected Calibration Error (ECE)**.

### 1.5 Stopping Conditions
Probe selection terminates as soon as **any** condition holds:
1. **Confidence achieved:** $\max_i P(c_i \mid E) \ge \tau_{\text{conf}}$ (proposed initial default: `0.85`).
2. **Uncertainty sufficiently low:** $H(C \mid E) \le \tau_H$ (proposed initial default: `0.40` bits).
3. **Diagnostic budget exhausted:** $\sum_{q \in Q_{\text{run}}} \text{Cost}(q) \ge B_{\max}$ or probe count $\ge N_{\max}$ (e.g., `5` probes per incident).
4. **Diminishing marginal utility:** $\max_{q \in Q_{\text{eligible}}} \text{Utility}(q) < \tau_{\min}$.
5. **Safety / exhaustion:** No eligible read-only probes remain (e.g., target unreachable, cooldown active, or policy denies).

---

## 2. Contribution 2: Behavioral Invariant-Based Observability

### 2.1 Motivation
Traditional infrastructure metrics (CPU, memory, up/down) and HTTP status codes miss **silent semantic failures**. `MyCineBook` exhibits concrete verified examples from Phase 0:
- `catalog-service`'s `BookingServiceClient` always receives `0` active bookings (returns HTTP `200` to owner while silently bypassing conflict warnings).
- `booking-service`'s `NotificationClient` omits `X-Internal-Api-Key` (swallows `401` and logs a `WARN`, while booking returns `200`).
- `notification-service` returns HTTP `200` with `{ "success": false }` on email delivery failure.
- `payment-service`'s `PaymentService.verifyAndBook()` rolls back `FAILED`/`REFUNDED` updates to `CREATED` when throwing `ApiException`.

### 2.2 Configurable Invariant Definitions (Derived from Verified `MyCineBook` Logic)

Each invariant is stored declaratively (`behavioral_invariants` table) with `expression_spec`, `adapter_type` (`SQL_READONLY` or `HTTP_GET`), `severity`, `baseline_known` flag, and `timeout_ms`.

| ID | Invariant Rule | Source Evidence | Adapter | Silent Failure Caught |
| :--- | :--- | :--- | :--- | :--- |
| **INV-1** | Every non-`CANCELLED` booking has a matching `seat_lock(showtime_id, seat_no)`; zero locks remain for `CANCELLED` bookings | `SeatLock.java`, `BookingService.java:128-132,193-197` | `SQL_READONLY` | Orphan locks or double-bookable seats |
| **INV-2** | Within every `booking_group`, rows agree on `cust_id`, `showtime_id`, `status`, `payment_reference`, and `booking_ref == booking_group + "_" + seat_no` | `BookingService.java:110-137` | `SQL_READONLY` | Partial group commits / corruption |
| **INV-3** | Every `payment_order` with `status='PAID'` has non-null `razorpay_payment_id` and matching `booking_group` in `booking` DB | `PaymentService.java:98-115` | `SQL_READONLY` (cross-schema) | Charged customers without tickets |
| **INV-4** | Failed post-capture bookings leave `payment_order` in `status='REFUNDED'` with non-null `refund_id` (baseline defect!) | `PaymentService.java:117-138` | `SQL_READONLY` + log ref | `@Transactional` rollback silently losing refund state |
| **INV-5** | Every `CANCELLED` booking satisfied cancellation ≥ 2 hours before showtime | `BookingService.java:185-189` | `SQL_READONLY` | Policy bypass / timezone skew (`UTC` vs local) |
| **INV-6** | Gateway blocks `/api/bookings/internal/active-count` with HTTP `404` | `InternalPathBlockFilter.java:23-27` | `HTTP_GET` | Filter regression exposing internal endpoints |
| **INV-7** | Unapproved owners (`is_active=false`) cannot obtain JWTs | `OwnerAuthService.java:76` | `SQL_READONLY` / audit | Auth bypass |
| **INV-8** | No overlapping showtimes on same `(theater_id, screen, show_date)` | `ShowtimeService.java:127-139` | `SQL_READONLY` | Concurrent / midnight-spanning schedule overlap |
| **INV-9** | At most 1 review per `booking_id` with `1 <= rating <= 5` | `Review.java:7` | `SQL_READONLY` | Constraint violation / data corruption |
| **INV-10** | Cumulative `PAID` settlements per owner do not exceed `ownerShare` | `SettlementService.java:59-67,85-100` | `SQL_READONLY` | Overpayment / commission drift |
| **INV-11** | `screen_layout.total_seat_count` matches sum of rows in `layout_json`, and categories exist in `seat_category` | `ScreenLayoutService.java:55-73` | `SQL_READONLY` | Corrupt screen layout / pricing fallback |

---

## 3. Contribution 3: Evidence-Supported Root-Cause Analysis

### 3.1 Interpretable Scoring Model
For each candidate root cause $c_i \in C$ linked to an incident, the transparent weighted score is:

$$s_i = w_m S_{\text{metric}}(c_i) + w_\ell S_{\text{log}}(c_i) + w_t S_{\text{trace}}(c_i) + w_g S_{\text{graph}}(c_i) + w_b S_{\text{inv}}(c_i) + w_p S_{\text{probe}}(c_i) - w_x S_{\text{contra}}(c_i)$$

where each sub-score is normalized to $[0, 1]$ and weights are persisted per run for full reproducibility.

### 3.2 Explicit Evidence Tri-State
For **every** ranked candidate, AURA-Ops stores and displays three distinct evidence buckets:
- **`SUPPORTING`:** Signals consistent with $c_i$ (e.g., high latency on `booking-service`, Hikari wait log, `INV-1` violation).
- **`CONTRADICTING`:** Signals arguing *against* $c_i$ (e.g., `booking-service` direct DB probe fast while `payment-service` Razorpay call times out).
- **`MISSING`:** Expected telemetry unavailable (e.g., `logging` or `tracing` profile stopped, Actuator not enabled, probe timed out).

### 3.3 Correlation vs. Experimentally Validated Causation
Each candidate carries a `causal_status` label:
- **`CORRELATED`:** Ranked from observational passive telemetry alone (metrics/logs/traces co-occurring in time).
- **`INTERVENTION_SUPPORTED`:** Posterior probability crossed $\tau_{\text{conf}}$ *after* targeted active probe confirmation reduced competing hypotheses.
- **`EXPERIMENTALLY_VALIDATED`:** Verified either via controlled fault-injection ground truth (benchmark mode) or successful targeted remediation + passed post-recovery verification (runtime mode).

---

## 4. Contribution 4: Verified and Safe Progressive Remediation

### 4.1 Progressive Workflow
1. **Recommendation:** Match top candidate (with `causal_status` and confidence) to allowlisted playbook entries.
2. **Allowlist & Schema Validation:** Reject any action not registered in the allowlist with validated typed parameters.
3. **Risk & Blast-Radius Assessment:** Compute risk (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`) from affected service tier (e.g., `payment-service` & `mysql-db` = high blast radius) and dependent downstream edges in the dependency graph.
4. **Approval Gate:** Default `SIMULATED` mode for early phases; any non-trivial or real mutating action requires explicit human `APPROVER` sign-off.
5. **Limited-Scope Execution:** Execute against a single target with strict timeout, rate limit, and idempotency key.
6. **Post-Recovery Verification:** Re-run target liveness, metric stabilization window, and associated behavioral invariants (`INV-*`).
7. **Rollback & Escalation:** If verification fails, trigger the registered inverse/rollback action (if safe) and transition incident to `ESCALATED` for human intervention.

### 4.2 Initial Phase Safety Boundary
During initial development and experiments, **only read-only diagnostic probes and `SIMULATED` remediation actions** are permitted. Real service restarts or config rollbacks require an explicit future phase approval and feature-flag opt-in.

---

## 5. Open Research Questions (To Validate Empirically)
1. How much diagnostic cost reduction does `Utility(q)` achieve vs. fixed-sequence and always-on telemetry while preserving Top-1/Top-3 RCA accuracy?
2. Which `MyCineBook` silent failures are detected *exclusively* by behavioral invariants vs. standard metrics/logs/traces?
3. How sensitive is Bayesian probe selection to initial expert-seeded vs. calibrated likelihood matrices $P(O_q \mid C)$?
---

## 6. Phase 12E Empirical Evidence Update (`2026-12-26`)

> **Honest Status:** Zero peer-reviewed novelty claims are made. See [RESEARCH_QUESTIONS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/RESEARCH_QUESTIONS.md), [STATISTICAL_ANALYSIS.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/STATISTICAL_ANALYSIS.md), [BASELINE_COMPARISON.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/BASELINE_COMPARISON.md), and [ABLATION_STUDY.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/ABLATION_STUDY.md).

- **Active Observability (`RQ1` = `INCONCLUSIVE`, `RQ2` = `PARTIALLY_SUPPORTED`):** Under non-circular mismatched-world evaluation (`calib=60`, `test=40`), `IG_OVER_COST` cut shifted cost to **`22.9%`** of `ALWAYS_ON` (`2.1172` vs `9.2432`), and empirical calibration reduced `ALWAYS_ON` high-confidence wrong diagnoses **`17 → 7`** (`IG_OVER_COST`: **`6 → 0`**), but **zero** MRR comparisons reached Holm-Bonferroni significance (`α=0.05`).
- **Behavioral Invariants (`RQ3` = `PARTIALLY_SUPPORTED`):** Removing invariants (`A2`) caused the largest MRR drop on `F02–F12` (`0.6792 → 0.4974`, `-0.1818`). Live DB coverage stays `1/11` (`9.09%`) pending `12C-06`.
- **Progressive Verification (`RQ4` = `PARTIALLY_SUPPORTED`):** Eliminated simulated false closures (`0.50 → 0.00` across 6 `SimulationScenario` states; `SIMULATION_ONLY`).
- **Resource Efficiency (`RQ5` = `PARTIALLY_SUPPORTED`):** All `15/15` containers run in **`3,613.1 MiB`** inside the `7.602 GiB` Docker cap (`0.65 GB` host free RAM).
