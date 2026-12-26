# AURA-Ops — Software Requirements Specification (SRS)

> **Project Name:** AURA-Ops (*Active Uncertainty-Guided Root-Cause Analysis and Verified Remediation in Self-Healing Cloud Applications*)  
> **Document Version:** 1.0 (Phase 1 — Proposed Specification)  
> **Status:** Draft — Pending Developer Approval  
> **Target System (Verified in Phase 0):** `MyCineBook/` (7 Spring Boot `3.3.5` services + React `19` frontend + MySQL `8.0`)  
> **Target Development Host:** Windows 11, 8 GB RAM, local-first (no cloud/VPS required)

> [!NOTE]
> **Fact vs. Design Convention:** Any claim referencing `MyCineBook/` endpoints, tables, ports, or defects is a **verified Phase 0 fact**. All AURA-Ops requirements, APIs, schemas, thresholds, and workflows below are **proposed Phase 1 designs** — nothing described here has been implemented or experimentally validated yet.

---

## 1. Project Introduction

**AURA-Ops** is a logically separate, local-first AIOps research platform that monitors, diagnoses, and safely guides remediation for the **MyCineBook** microservices application. It combines passive observability (metrics, logs, traces), business-level behavioral invariant checks, uncertainty-guided active diagnostic probing, evidence-backed root-cause ranking, and a safety-gated progressive remediation workflow with mandatory post-recovery verification.

### 1.1 Intended Audience
- Academic advisors, reviewers, and thesis examiners evaluating the research design.
- Backend, frontend, and DevOps engineers implementing Phases 2–5.
- Experimental evaluators reproducing fault-injection benchmarks.

### 1.2 Referenced Baseline Documents
- `docs/PROJECT_CONTEXT.md`
- `docs/CINEBOOK_SERVICE_INVENTORY.md`
- `docs/EXISTING_SYSTEM_ANALYSIS.md`
- `docs/PROJECT_STATUS.md`

---

## 2. Problem Statement

Modern microservice applications like `MyCineBook` exhibit complex synchronous call chains (e.g., `cinebook-frontend` → `api-gateway` → `payment-service` → `booking-service` → `catalog-service` / `notification-service`). Existing AIOps workflows face four key challenges:

1. **Passive telemetry blind spots:** Infrastructure metrics and HTTP status codes often appear healthy during silent business-logic failures (e.g., `catalog-service` always receiving `0` active bookings due to a response-envelope mismatch, or `payment-service` rolling back `REFUNDED` status on exception).
2. **Diagnostic uncertainty vs. telemetry overhead:** Collecting maximum-verbosity logs, full traces, and deep DB diagnostics at all times is prohibitively expensive on resource-constrained systems (such as an 8 GB RAM local laptop), whereas minimal passive telemetry leaves multiple root-cause hypotheses indistinguishable.
3. **Opaque, unverified root-cause attribution:** Black-box correlation models fail to separate correlation from causation and rarely preserve supporting, contradictory, and missing evidence transparently for operators.
4. **Unsafe automated remediation:** Unconstrained auto-healing (especially arbitrary shell execution or unverified retries) risks amplifying incidents, breaking financial consistency (e.g., Razorpay payments vs. seat locks), or masking underlying failures.

---

## 3. Research Objectives

| ID | Objective | Primary Contribution |
| :--- | :--- | :--- |
| **RO-1** | Formulate and evaluate an entropy-reduction, cost-normalized probe selection policy (`Utility(q)`) that reduces diagnostic uncertainty with lower overhead than always-on or fixed probing. | Uncertainty-Guided Active Observability |
| **RO-2** | Define executable business-domain invariants derived directly from `MyCineBook` logic to detect silent correctness failures missed by infrastructure metrics and HTTP status codes. | Behavioral Invariant-Based Observability |
| **RO-3** | Construct an interpretable, evidence-backed root-cause ranking engine that tracks supporting, contradictory, and missing evidence per candidate and separates correlation from experimentally validated causation. | Evidence-Supported RCA |
| **RO-4** | Enforce a safety-gated, allowlisted, progressive remediation lifecycle with mandatory post-recovery invariant verification, rollback, and human escalation. | Verified & Safe Progressive Remediation |
| **RO-5** | Demonstrate reproducible, resource-conscious evaluation on a Windows 11 / 8 GB RAM local-first setup using Docker Compose profiles and controlled fault injection. | Reproducible Evaluation Harness |

---

## 4. Project Scope

### 4.1 In Scope
- Non-invasive monitoring and diagnosis of the 7 Spring Boot services (`api-gateway`, `auth-service`, `catalog-service`, `booking-service`, `payment-service`, `notification-service`, `admin-service`), `cinebook-frontend`, and `mysql-db`.
- Minimal, opt-in observability instrumentation plan (documented for later approval — Actuator/Micrometer/OTel) without altering `MyCineBook` business logic.
- FastAPI backend (`backend/`), React dashboard (`frontend/`), MySQL persistence for AURA-Ops metadata, observability stack (`observability/`), fault-injection/evaluation harness (`experiments/`), and automated tests (`tests/`).
- **Initial remediation scope:** Simulated recovery actions and strictly read-only diagnostic probes only.

### 4.2 Out of Scope
- Rewriting or changing `MyCineBook` business workflows, schemas, or payment/auth logic.
- Arbitrary shell command execution or unrestricted LLM/AI-generated recovery scripts.
- Live monetary transactions or automatic refunds against production Razorpay accounts.
- Mandatory cloud/VPS deployment or commercial SaaS APM tooling.
- Multi-tenant enterprise SSO or Kubernetes-scale autoscaling (beyond optional future work).

---

## 5. Functional Requirements

Priority key: **M** = Must Have, **S** = Should Have, **C** = Could Have.

### 5.1 Monitoring & Telemetry Ingestion
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-MON-01** | M | The system shall register and track the 9 verified `MyCineBook` components (`api-gateway`, `auth-service`, `catalog-service`, `booking-service`, `payment-service`, `notification-service`, `admin-service`, `cinebook-frontend`, `mysql-db`) with ports, roles, and dependency edges. |
| **FR-MON-02** | M | The system shall ingest/query normalized metrics from Prometheus (`:9090`), structured log references from Loki (`:3100`), and trace references from the selected trace backend without storing bulk raw telemetry in MySQL. |
| **FR-MON-03** | M | The system shall operate gracefully when optional telemetry sources (e.g., Loki or tracing profile) are stopped to save RAM, recording missing sources explicitly as unavailable evidence. |
| **FR-MON-04** | S | The system shall normalize heterogeneous telemetry signals into a common schema (`timestamp`, `service_id`, `signal_type`, `metric_or_event_key`, `value`, `labels`, `external_ref`). |
| **FR-MON-05** | S | The system shall expose service health summaries combining TCP/HTTP liveness, Actuator status (when enabled), and last-observed telemetry timestamp. |

### 5.2 Anomaly Detection & Incident Correlation
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-ANM-01** | M | The system shall detect metric anomalies (latency spikes, error-rate bursts, throughput drops, resource saturation) using lightweight, configurable detectors (e.g., rolling Z-score/MAD, EWMA, static SLO thresholds) suitable for 8 GB RAM. |
| **FR-ANM-02** | M | The system shall detect log-pattern anomalies (error-keyword/exception bursts, auth failures, connection refusals, mail failures) via Loki LogQL queries when the logging profile is active. |
| **FR-ANM-03** | S | The system shall support pluggable detector adapters so baseline and ML detectors (e.g., Isolation Forest) can be compared during experiments without changing downstream pipelines. |
| **FR-INC-01** | M | The system shall correlate temporally and topologically related anomalies and invariant violations into a single `Incident` record using the service dependency graph and a configurable correlation time window. |
| **FR-INC-02** | M | The system shall maintain explicit incident lifecycle states: `OPEN`, `INVESTIGATING`, `AWAITING_APPROVAL`, `REMEDIATING`, `VERIFYING`, `RESOLVED`, `ESCALATED`, `CLOSED`. |
| **FR-INC-03** | M | The system shall deduplicate repeated alerts belonging to an active incident to prevent alert storms. |

### 5.3 Evidence Management & Root-Cause Analysis (RCA)
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-EVD-01** | M | The system shall persist structured `Evidence` records linked to incidents, storing external query/reference pointers (PromQL, LogQL, trace ID, SQL probe ID), timestamps, severity, and payload hashes rather than raw high-volume dumps. |
| **FR-EVD-02** | M | Every root-cause candidate shall explicitly classify linked evidence as `SUPPORTING`, `CONTRADICTING`, or `MISSING`. |
| **FR-RCA-01** | M | The system shall maintain a directed service dependency graph of `MyCineBook` derived from Phase 0 findings (including synchronous HTTP edges, DB edges, and external dependencies). |
| **FR-RCA-02** | M | The system shall generate and rank candidate root causes `C = {c_1, ..., c_k}` using a transparent, interpretable scoring function combining metrics, logs, traces, topology, behavioral invariants, and active probe outcomes. |
| **FR-RCA-03** | M | The system shall expose causal-confidence labels distinguishing `CORRELATED` hypotheses from `EXPERIMENTALLY_VALIDATED` causes (e.g., confirmed via targeted probe or controlled remediation verification). |
| **FR-RCA-04** | S | The system shall record scoring feature breakdowns per candidate so rankings are auditable and reproducible. |

### 5.4 Uncertainty Estimation & Active Observability
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-UNC-01** | M | The system shall convert candidate scores into a normalized probability distribution `P(C | E)` and compute Shannon entropy `H(C | E)` at each diagnosis iteration. |
| **FR-ACT-01** | M | The system shall maintain a registry of strictly read-only, allowlisted diagnostic probes with typed parameters, target service scope, estimated execution cost `Cost(q)`, timeout, and outcome likelihood model `P(O_q | C)`. |
| **FR-ACT-02** | M | The system shall rank eligible probes using `Utility(q) = [H(C | E) - E[H(C | E, q)]] / Cost(q)` and recommend or execute the highest-utility probe within budget. |
| **FR-ACT-03** | M | The system shall enforce stopping conditions based on confidence threshold (`max P(C|E) >= tau_conf`), entropy threshold (`H(C|E) <= tau_H`), remaining cost/probe budget, safety constraints, and marginal utility (`max Utility(q) < tau_min`). |
| **FR-ACT-04** | M | The system shall update candidate posterior probabilities `P(C | E, o)` via Bayes' rule after each probe observation and log the entropy delta. |
| **FR-ACT-05** | S | The system shall support configurable diagnostic policies (`NONE`, `FIXED_SEQUENCE`, `UNCERTAINTY_GUIDED`) to enable fair baseline ablation experiments. |

### 5.5 Behavioral Invariant Validation
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-INV-01** | M | The system shall store versioned, declarative behavioral invariant definitions mapped to verified `MyCineBook` business rules (`INV-1` through `INV-11` from Phase 0, starting with safe read-only SQL/HTTP checks). |
| **FR-INV-02** | M | The system shall evaluate enabled invariants on demand or on a configurable schedule using strictly read-only adapters and store `PASS`, `FAIL`, `UNKNOWN`, or `ERROR` outcomes with sample violation references (redacting any PII/secrets). |
| **FR-INV-03** | M | Invariant violations shall be able to trigger or enrich an `Incident` even when infrastructure metrics and HTTP status codes appear normal. |
| **FR-INV-04** | S | The system shall support flagging known baseline `MyCineBook` defects (e.g., `INV-4` rollback bug, `booking-service` → `notification-service` header gap) as `BASELINE_KNOWN` so they are distinguished from newly injected faults in experiments. |

### 5.6 Safe Remediation, Approvals & Post-Recovery Verification
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-REM-01** | M | The system shall recommend remediation actions exclusively from a signed/configured allowlist — never from arbitrary shell strings or free-form AI output. |
| **FR-REM-02** | M | Every recommended action shall include a risk level (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), blast-radius estimate, target component, idempotency key, execution mode (`SIMULATED` or `REAL`), timeout, and rollback strategy. |
| **FR-REM-03** | M | **Initial Phase Constraint:** All remediation executions in early implementation phases shall default to `SIMULATED` mode; real mutating actions against `MyCineBook` require explicit opt-in configuration and human approval. |
| **FR-APP-01** | M | Actions exceeding the configured auto-approval risk tier (default: anything above `LOW` simulated) shall require explicit approval (`APPROVED` / `REJECTED` with reviewer identity and rationale) before execution. |
| **FR-VER-01** | M | After every remediation execution, the system shall execute a post-recovery verification suite combining target health probes, relevant metric stabilization checks, and linked behavioral invariant checks. |
| **FR-VER-02** | M | If verification fails or exceeds timeout, the system shall execute the registered rollback action (if available and safe), transition the incident to `ESCALATED`, and notify the operator. |

### 5.7 Auditing, Dashboard & Administration
| ID | Priority | Requirement |
| :--- | :---: | :--- |
| **FR-AUD-01** | M | The system shall record an immutable append-only audit log of all state transitions, probe executions, policy decisions, approvals, remediations, verifications, and rollbacks. |
| **FR-UI-01** | M | The React dashboard shall display service health, active incidents, anomaly timelines, ranked RCA candidates with supporting/contradicting/missing evidence, uncertainty/entropy curve across probes, invariant status, pending approvals, and audit trail. |
| **FR-API-01** | M | The FastAPI backend shall expose versioned REST APIs (`/api/v1/*`) covering health, services, telemetry, anomalies, incidents, rca, evidence, diagnostics, invariants, remediation, approvals, verification, and audit. |

---

## 6. Non-Functional Requirements

| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-PERF-01** | Diagnostic Latency | Active probe selection computation (`Utility(q)` over ≤ 20 candidates × ≤ 30 probes) shall complete in `< 200 ms` on local CPU. |
| **NFR-PERF-02** | API Responsiveness | Standard dashboard read APIs shall respond in `< 500 ms` p95 under single-operator local workload (excluding slow external telemetry queries). |
| **NFR-RES-01** | Memory Budget | AURA-Ops core backend (FastAPI) shall target `< 200 MB` RSS; combined **core profile** shall fit within **8 GB RAM** Windows 11 using staged Docker Compose profiles (see `docs/ARCHITECTURE.md` §7). |
| **NFR-SEC-01** | Safety & Injection | Zero execution of arbitrary shell commands; all SQL probes must use read-only DB credentials and parameterized allowlisted queries; telemetry text shall be treated as untrusted data. |
| **NFR-SEC-02** | Secret Protection | Zero plaintext secrets/JWTs/passwords stored in MySQL evidence, audit logs, or API responses; secrets injected solely via environment variables / `.env`. |
| **NFR-REL-01** | Graceful Degradation | Unavailability of Prometheus, Loki, trace store, or any `MyCineBook` service shall degrade cleanly to `UNKNOWN`/`MISSING` evidence rather than crashing the AURA-Ops backend. |
| **NFR-REL-02** | Idempotency | All probe trigger, approval, and remediation execution endpoints shall enforce idempotency keys to prevent duplicate side effects. |
| **NFR-OBS-01** | Self-Observability | AURA-Ops backend shall emit structured JSON logs with request/correlation IDs and expose `/health` and optional `/metrics`. |
| **NFR-MNT-01** | Modularity | Detection, RCA scoring, probe selection, invariant evaluation, and remediation adapters shall be decoupled behind Python protocol/interface classes to support ablation studies. |
| **NFR-REP-01** | Reproducibility | Experiment runs shall record config snapshots, random seeds, dataset/workload identifiers, and probe budgets so metrics are fully reproducible. |

---

## 7. System Constraints

1. **Non-modification of `MyCineBook` business logic:** Only optional, isolated observability hooks (e.g., Actuator/OTel agent) may be proposed in a later approved phase.
2. **8 GB RAM Windows 11 laptop constraint:** Full stack (`MyCineBook` + Prometheus + Loki + Tempo/Jaeger + Grafana + AURA-Ops) cannot be assumed to run simultaneously without profiles and JVM heap caps.
3. **Zero paid infrastructure:** All components must be open-source and runnable locally.
4. **Java version mismatch noted in Phase 0:** Installed host JDK is `25.0.2`, while `MyCineBook` targets Java `21`; compatibility must be verified before Phase 2 builds.
5. **Pre-existing MyCineBook baseline gaps:** Lack of Actuator, tracing, and `RestClient` timeouts constrains baseline passive telemetry until instrumentation is approved.
6. **Safety constraint:** Initial implementation strictly limits remediation to `SIMULATED` mode and probes to read-only operations.

---

## 8. User Roles & Permissions (RBAC)

| Role | Description | Key Permissions |
| :--- | :--- | :--- |
| `VIEWER` | Read-only researcher / observer | View services, telemetry summaries, anomalies, incidents, RCA rankings, evidence, invariants, audit trail |
| `OPERATOR` | Site reliability engineer / developer | `VIEWER` + acknowledge/escalate incidents, trigger allowlisted read-only diagnostic probes, run invariant checks, propose remediations |
| `APPROVER` | Authorized decision maker | `OPERATOR` + approve or reject `MEDIUM`/`HIGH` remediation requests, trigger manual rollback |
| `ADMIN` | Platform owner / lead researcher | Full access: manage service registry, probe registry, invariant definitions, safety policies, remediation allowlist, user roles, and experiment mode |
| `SYSTEM_AGENT` | Internal AURA-Ops scheduler/worker | Read telemetry, create anomalies/incidents, execute *auto-allowed* read-only probes and `SIMULATED` remediations within configured budget |

---

## 9. Key Use Cases

- **UC-1 — Silent Correctness Failure Detection:** Operator enables `INV-4` (payment-order consistency) and `INV-1` (seat-lock consistency). Even though HTTP metrics look normal or mixed, AURA-Ops detects orphan locks or missing `REFUNDED` states and opens an enriched incident.
- **UC-2 — Uncertainty-Guided Active Diagnosis:** During a checkout latency spike, initial metrics implicate both `payment-service` and `booking-service` (`H(C|E)` high). AURA-Ops computes `Utility(q)` across registered read-only probes, runs the highest-utility probe (e.g., DB pool / lock probe vs. Razorpay reachability probe), updates `P(C|E,o)`, and stops once `max P >= tau_conf`.
- **UC-3 — Evidence-Backed Root-Cause Review:** Operator opens an incident in the React dashboard to inspect why `booking-service` ranked #1 over `catalog-service`, reviewing supporting evidence, contradictory evidence, missing telemetry, and correlation vs. causation labels.
- **UC-4 — Safe Progressive Remediation & Verification:** AURA-Ops recommends an allowlisted action (e.g., `SIMULATED_SERVICE_RESTART` on `booking-service`). Policy engine checks risk tier, creates an approval request, awaits `APPROVER` sign-off, executes in simulated/sandbox mode, verifies health + invariants, and marks `RESOLVED` — or rolls back and `ESCALATES` on failure.
- **UC-5 — Baseline Ablation Benchmark:** Researcher runs the same controlled fault scenario across all 8 baseline configurations defined in `docs/EXPERIMENT_PLAN.md` and exports precision/recall, Top-k RCA accuracy, MTTD, diagnostic cost, and verification pass rate.

---

## 10. Acceptance Criteria (High-Level for Implementation Phases)

- Every functional requirement marked **M** has automated unit/integration tests passing in `pytest`.
- Active probe selection demonstrably chooses the highest `Utility(q)` probe on deterministic unit test matrices and obeys all stopping conditions.
- At least 5 high-value `MyCineBook` invariants execute safely in read-only mode and detect seeded/simulated violations.
- Any attempt to register or execute a non-allowlisted action, shell command, or mutating SQL query is deterministically rejected and recorded in the audit log.
- Remediation cannot transition to `RESOLVED` without passing a linked verification record.
- Running the **Core** + **Metrics** profiles remains stable under documented memory limits.

---

## 11. Assumptions and Limitations

### Assumptions
- `MyCineBook` can be started locally (native JARs or Docker Compose) once JDK 21 compatibility and MySQL SSL settings are confirmed.
- Prometheus/Loki/trace backends run locally via Docker Compose profiles on non-conflicting ports.
- Probability priors `P(C)` and likelihood matrices `P(O_q | C)` are initially expert-informed and subsequently calibrated via controlled experiments.

### Limitations
- Single-node local fault injection does not capture full multi-region cloud network physics, noisy neighbors, or hyperscale cardinality.
- Without production traffic, synthetic workloads must approximate realistic ticket-rush bursts and normal browsing mixes.
- Novelty claims remain *hypotheses* until literature review and empirical benchmarks are completed.

---

## 12. Requirement Traceability Matrix

| Research Objective | Functional Requirements | Primary Architecture Component | Primary Data Entity | API Group | Experiment Coverage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RO-1** (Active Observability) | `FR-UNC-01`, `FR-ACT-01..05` | Uncertainty Estimator, Probe Registry, Info-Gain Selector | `diagnostic_probes`, `probe_executions`, `root_cause_candidates` | `/diagnostics`, `/rca` | Exp 3 (Active vs Fixed vs Always-On) |
| **RO-2** (Behavioral Invariants) | `FR-INV-01..04` | Behavioral Invariant Evaluator | `behavioral_invariants`, `invariant_evaluations` | `/invariants` | Exp 4 (With vs Without Invariants) |
| **RO-3** (Evidence-Supported RCA) | `FR-MON-01..05`, `FR-ANM-01..03`, `FR-INC-01..03`, `FR-EVD-01..02`, `FR-RCA-01..04` | Ingestion, Normalization, Anomaly Detector, Correlator, Graph, Evidence Mgr, RCA Engine | `services`, `anomalies`, `incidents`, `evidence_references`, `root_cause_candidates` | `/services`, `/telemetry`, `/anomalies`, `/incidents`, `/evidence`, `/rca` | Exp 1 & 2 (Anomaly + RCA Baselines) |
| **RO-4** (Verified Safe Remediation) | `FR-REM-01..03`, `FR-APP-01`, `FR-VER-01..02`, `FR-AUD-01` | Remediation Recommender, Safety Policy, Approval Workflow, Execution Adapter, Verifier, Audit Logger | `remediation_actions`, `recovery_approvals`, `recovery_executions`, `recovery_verifications`, `audit_events` | `/remediation`, `/approvals`, `/verification`, `/audit` | Exp 5 (With vs Without Verification) |
| **RO-5** (Reproducible Local Eval) | `FR-UI-01`, `FR-API-01`, `NFR-RES-01`, `NFR-REP-01` | FastAPI Backend, React Dashboard, Profiled Compose Stack | All | `/health`, All | All Experiments (Resource Profiling) |
