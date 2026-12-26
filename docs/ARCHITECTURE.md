# AURA-Ops — System Architecture

> **Status:** Phase 1 Architecture Verified & Updated for Phase 3 Integration (Phases 0–3 Operational; Phase 4 Backend Not Yet Implemented)  
> **Note:** On Windows (case-insensitive NTFS), this document replaces the minimal pre-Phase-0 scaffold file `docs/architecture.md`.  
> **Target System (Verified in Phase 0):** `MyCineBook/`

---

## 1. Architectural Principles

1. **Logical Separation & Non-Invasiveness:** AURA-Ops lives entirely outside `MyCineBook/` business logic. `MyCineBook` operates independently; AURA-Ops observes via standard telemetry protocols, read-only probes, and safety-gated adapters.
2. **Modular Pipeline Design:** Every intelligence stage (detection, correlation, RCA, uncertainty estimation, probe selection, invariant evaluation, policy enforcement, remediation, verification) is an isolated Python module behind explicit interfaces to enable ablation experiments.
3. **Reference-Based Persistence:** MySQL stores structured metadata, incident state, evidence *references*, and audit trails — **never** high-volume raw metrics, log streams, or full trace spans.
4. **Fail-Safe & Graceful Degradation:** Missing telemetry sources (e.g., stopped Loki or trace store) become explicit `MISSING` evidence rather than crashes.
5. **Resource-Conscious Profiles:** Every heavyweight subsystem is isolated behind optional Docker Compose profiles so development works on a **Windows 11 / 8 GB RAM** laptop.

---

## 2. Overall System Architecture

```mermaid
flowchart TB
    subgraph ClientLayer["Users and Operators"]
        CUser["CineBook End User"]
        OpsUser["AURA-Ops Operator / Researcher"]
    end

    subgraph TargetLayer["Layer 1: Existing MyCineBook (Target System)"]
        CineFE["cinebook-frontend (:80)"]
        CineGW["api-gateway (:8080 / internal :9091)"]
        CineSvcs["5 Public Spring Boot Services (8081-8084, 8086 / internal :9091)"]
        CineNotif["notification-service (:8085 / :9091 internal-only)"]
        CineDB[("MyCineBook MySQL 8.0 (3307->3306)")]
    end

    subgraph ObsLayer["Layer 2: Observability Layer (Profile-Controlled, 127.0.0.1)"]
        PROM["Prometheus v2.54.1 (:9090) - Metrics"]
        LOKI["Loki 3.1.1 (:3100) - Log Storage"]
        ALLOY["Grafana Alloy v1.5.1 (:12345) - Log Collector & Redaction"]
        OTEL["OTel Collector 0.114.0 (internal :4317/:4318)"]
        TRACE["Grafana Tempo 2.6.1 (:3200) - Traces"]
        GRAF["Grafana 11.2.2 (:3000) - Dashboards"]
    end

    subgraph AuraLayer["Layers 3-5: AURA-Ops Platform (Separate System)"]
        AuraFE["React Dashboard (:5173) - frontend/"]
        AuraBE["FastAPI Backend (:8000) - backend/"]
        AuraDB[("AURA-Ops MySQL Schema: aura_ops")]
    end

    CUser --> CineFE --> CineGW --> CineSvcs --> CineDB
    CineSvcs --> CineNotif
    OpsUser --> AuraFE -->|"REST /api/v1/*"| AuraBE
    OpsUser -.->|"Explore / Dashboards"| GRAF

    CineGW & CineSvcs & CineNotif -->|"/actuator/prometheus (:9091, 15s)"| PROM
    CineGW & CineSvcs & CineNotif & CineFE & CineDB -->|"Docker stdout -> Alloy PII redaction"| ALLOY --> LOKI
    CineGW & CineSvcs & CineNotif -->|"OTLP :4318 (OTel Java Agent v2.11.0)"| OTEL --> TRACE

    PROM --> GRAF
    LOKI --> GRAF
    TRACE --> GRAF

    AuraBE -->|"PromQL"| PROM
    AuraBE -->|"LogQL"| LOKI
    AuraBE -.->|"TraceQL / HTTP"| TRACE
    AuraBE -->|"Read/Write Metadata"| AuraDB
    AuraBE -->|"Read-Only Probes / Gated Adapters"| CineGW
    AuraBE -.->|"Read-Only SQL (SELECT-only)"| CineDB
```

### 2.1 Trace Storage Backend Evaluation

| Candidate | Pros (8 GB Local-First) | Cons | Selection Decision |
| :--- | :--- | :--- | :--- |
| **Grafana Tempo (monolithic local filesystem)** | Single lightweight binary (~100–250 MB idle), zero Elasticsearch/Cassandra dependency, native Grafana datasource + Loki/Prometheus correlation | Fewer ad-hoc tag search features on huge datasets | **Selected (Optional Profile)** — Best fit for 8 GB RAM and existing Grafana/Loki stack |
| Jaeger (all-in-one in-memory / Badger) | Very easy setup, familiar UI | In-memory loses traces on restart; weaker Grafana correlation ergonomics | Alternative fallback if Tempo integration hits issues |
| Zipkin | Lightweight Java server | Extra JVM overhead on 8 GB laptop | Rejected |
| OpenTelemetry + Elasticsearch/OpenSearch | Rich indexing | Requires 2–4+ GB RAM alone — infeasible on 8 GB laptop | Rejected |

> **Compatibility note:** Trace backend is deployed **only** inside the optional `tracing` Docker Compose profile, never required for core operation.

### 2.2 MySQL Persistence Compatibility & Resource Assessment

- **Reuse vs. Separate Instance:** On an 8 GB RAM laptop, running a *second* MySQL 8.0 daemon wastes ~250–400 MB RAM. **Recommended:** host a logically isolated database schema (`aura_ops`) with a dedicated least-privilege user inside the existing MySQL 8.0 instance during local 8 GB development, with clean SQLAlchemy/env configuration (`AURA_DB_URL`) so 16 GB/dedicated hosts can point to a separate MySQL container without code changes.
- **SQLite fallback (unit tests only):** Unit tests and ultra-low-RAM dry runs may use SQLite via SQLAlchemy abstraction, while canonical schema validation uses MySQL `8.0`.

---

## 3. Existing `MyCineBook` Service Dependencies (Verified Phase 0 Facts)

```mermaid
flowchart LR
    FE["cinebook-frontend (:80 / :5173)"]
    GW["api-gateway (:8080)"]
    AUTH["auth-service (:8081)"]
    CAT["catalog-service (:8082)"]
    BOOK["booking-service (:8083)"]
    PAY["payment-service (:8084)"]
    NOTIF["notification-service (:8085) Internal"]
    ADMIN["admin-service (:8086)"]
    DB[("MySQL 8.0 (:3306) - 5 DBs")]
    SMTP["Gmail SMTP (:587)"]
    RZP["Razorpay API"]
    AZ["Azure Blob Storage"]

    FE --> GW
    GW -->|"/api/auth/**"| AUTH
    GW -->|"/api/catalog/**"| CAT
    GW -->|"/api/bookings/** (blocks /internal/)"| BOOK
    GW -->|"/api/payments/**"| PAY
    GW -->|"/api/admin/**"| ADMIN

    CAT -->|"GET /internal/active-count (API Key)"| BOOK
    CAT -->|"GET /movies/{id}/reviews"| BOOK
    BOOK -->|"GET /showtimes/{id}"| CAT
    BOOK -->|"POST /booking-confirmation (missing key)"| NOTIF
    PAY -->|"POST /internal/quote (API Key)"| BOOK
    PAY -->|"POST /internal/confirm-paid (API Key)"| BOOK
    ADMIN -->|"GET /admin/* (Fwd JWT)"| AUTH
    ADMIN -->|"GET /admin/* (Fwd JWT)"| CAT
    ADMIN -->|"GET /admin/* (Fwd JWT)"| BOOK

    AUTH --> DB
    CAT --> DB
    BOOK --> DB
    PAY --> DB
    ADMIN --> DB
    AUTH --> SMTP
    NOTIF --> SMTP
    PAY --> RZP
    CAT --> AZ
```

*Evidence:* `MyCineBook/api-gateway/src/main/resources/application.yml:27-54`, `MyCineBook/*/src/main/java/com/cinebook/*/service/*Client.java`, and `docs/EXISTING_SYSTEM_ANALYSIS.md`.

---

## 4. AURA-Ops Modular Backend Component Architecture

```mermaid
flowchart TB
    API["FastAPI REST Layer (/api/v1/*)"]

    subgraph Pipeline["Detection and Diagnosis Pipeline"]
        ING["Telemetry Ingestion"]
        NORM["Data Normalization"]
        ANOM["Anomaly Detection"]
        CORR["Incident Correlation"]
        GRAPH["Service Dependency Graph"]
        EVD["Evidence Manager"]
        RCA["Root-Cause Analysis Engine"]
    end

    subgraph ActiveObs["Uncertainty-Guided Active Observability"]
        UNC["Uncertainty Estimator"]
        REG["Diagnostic Probe Registry"]
        SEL["Info-Gain Probe Selector"]
        EXEP["Read-Only Probe Executor"]
    end

    subgraph Invariants["Domain Correctness Layer"]
        INV["Behavioral Invariant Evaluator"]
    end

    subgraph Remediation["Safe Remediation and Verification"]
        REM["Remediation Recommender"]
        POL["Safety Policy Engine"]
        APP["Approval Workflow"]
        ADAPT["Recovery Execution Adapter"]
        VER["Post-Recovery Verifier"]
    end

    AUD["Immutable Audit Logger"]
    REPO[("MySQL Repository Layer")]

    API --> ING
    API --> INV
    API --> REM
    API --> APP
    API --> AUD
    ING --> NORM --> ANOM --> CORR
    INV -->|"Violations"| CORR
    INV -->|"Evidence"| EVD
    INV -->|"Post-checks"| VER
    GRAPH --> CORR
    GRAPH --> RCA
    CORR --> EVD --> RCA --> UNC
    UNC --> SEL
    REG --> SEL
    SEL --> EXEP --> EVD
    RCA --> REM --> POL --> APP --> ADAPT --> VER
    VER -->|"Resolve or Rollback/Escalate"| CORR
    Pipeline --> AUD
    ActiveObs --> AUD
    Invariants --> AUD
    Remediation --> AUD
    REPO --> Pipeline
    REPO --> ActiveObs
    REPO --> Invariants
    REPO --> Remediation
    AUD --> REPO
```

### 4.1 Component Specification Matrix

| # | Component | Responsibility | Inputs | Outputs | Interfaces | Dependencies | Failure Handling |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Telemetry Ingestion** | Query Prometheus, Loki, Tempo on poll/demand | Query specs, time range, service filter | Raw metric/log/trace payloads | `TelemetryClient` protocol | `httpx`, profile flags | Circuit-break per source; return `UNAVAILABLE` tag |
| 2 | **Data Normalization** | Convert raw payloads to unified signal schema | Raw PromQL/LogQL/Tempo JSON | `NormalizedSignal[]` | `normalize(raw) -> list` | Pydantic models | Drop malformed records, increment parse-error counter |
| 3 | **Anomaly Detection** | Detect point/window anomalies & log bursts | `NormalizedSignal[]`, baselines | `AnomalyEvent[]` | `AnomalyDetector.detect()` | `numpy`/`statistics` (optional `scikit-learn`) | Skip insufficient windows; emit `INSUFFICIENT_DATA` |
| 4 | **Incident Correlation** | Cluster anomalies + invariant fails into incidents | `AnomalyEvent[]`, `InvariantEval[]`, graph | Created/updated `Incident` | `IncidentCorrelator.correlate()` | Service Graph, MySQL | Idempotent window keys; fallback to time-only grouping |
| 5 | **Service Dependency Graph** | Store & query `MyCineBook` service/DB/external edges | Static seed + runtime discovery | Upstream/downstream paths, hop distance | `DependencyGraph.ancestors/descendants()` | MySQL `services` / config | Cache in memory; reload safely on registry update |
| 6 | **Evidence Manager** | Persist & classify evidence references per candidate | Signals, probe results, invariant evals | `EvidenceRef` (`SUPPORTING`/`CONTRADICTING`/`MISSING`) | `EvidenceStore.record()` | MySQL, redaction filter | Redact secrets/PII before persist; hash external refs |
| 7 | **Root-Cause Analysis** | Score & rank candidate root causes transparently | `Incident`, `EvidenceRef[]`, graph | Ranked `RootCauseCandidate[]` + breakdown | `RCAEngine.rank()` | Evidence Mgr, Graph | Return explicit `LOW_CONFIDENCE` if evidence sparse |
| 8 | **Uncertainty Estimator** | Map candidate scores to `P(C|E)` & compute entropy `H(C|E)` | `RootCauseCandidate[]` | Probability distribution, `H`, `max P` | `UncertaintyEstimator.entropy()` | `math` / `numpy` | Guard `0 log 0 = 0`; re-normalize on NaN/underflow |
| 9 | **Diagnostic Probe Registry** | Maintain allowlisted read-only probes, costs & likelihoods | Probe YAML/DB definitions | Validated `DiagnosticProbe` specs | `ProbeRegistry.list_eligible()` | MySQL, policy validator | Reject non-read-only or unparameterized definitions |
| 10 | **Info-Gain Probe Selector** | Compute `Utility(q)` & evaluate stopping conditions | `P(C|E)`, eligible probes, budget | Next probe `q*` or `STOP(reason)` | `ProbeSelector.select_next()` | Uncertainty Est., Registry | Stop safely if budget exhausted or `Utility <= 0` |
| 11 | **Behavioral Invariant Evaluator** | Execute declarative business checks (`INV-1..11`) | Invariant spec, read-only adapters | `InvariantEvaluation` (`PASS`/`FAIL`/`UNKNOWN`/`ERROR`) | `InvariantRunner.evaluate()` | RO MySQL user, HTTP RO | Strict query timeout; classify DB down as `ERROR` |
| 12 | **Remediation Recommender** | Map top root cause to allowlisted playbook actions | Top `RootCauseCandidate`, context | `RemediationProposal[]` | `PlaybookMatcher.recommend()` | Allowlist config | Return `NO_SAFE_ACTION` → escalate to human |
| 13 | **Safety Policy Engine** | Enforce allowlist, risk tier, blast radius, rate limits | `RemediationProposal`, current state | `PolicyDecision` (`ALLOW_AUTO`/`REQUIRE_APPROVAL`/`DENY`) | `PolicyEngine.evaluate()` | Policy YAML/DB | Fail-closed: default `DENY` on policy evaluation error |
| 14 | **Approval Workflow** | Manage human approval lifecycle, expiry & rationale | `PolicyDecision`, approver action | `RecoveryApproval` state | `ApprovalService.decide()` | RBAC, MySQL | Auto-expire stale requests; never execute unapproved |
| 15 | **Recovery Execution Adapter** | Execute `SIMULATED` (or opted-in gated) actions | Approved `RemediationAction`, idempotency key | `RecoveryExecution` outcome | `ExecutionAdapter.execute()` | Docker/HTTP stub adapters | Hard timeout; idempotency check; zero raw shell |
| 16 | **Post-Recovery Verification** | Verify health + metrics + invariants post-action | `RecoveryExecution`, target checks | `RecoveryVerification` (`PASSED`/`FAILED`) | `Verifier.verify()` | Telemetry, Invariants | Trigger rollback adapter + `ESCALATED` on fail |
| 17 | **Incident History & Auditing** | Append-only immutable log of all actions & decisions | Domain events from all modules | `AuditEvent` records | `AuditLogger.append()` | MySQL (insert-only role) | Never drop audit silently; fail-closed for remediations |

---

## 5. Data Flow & Operational Sequence Diagrams

### 5.1 Telemetry Data Flow

```mermaid
flowchart LR
    M["MyCineBook Services and MySQL"]
    P["Prometheus (Metrics)"]
    L["Loki (Logs)"]
    T["Tempo (Traces - Optional)"]

    ING["Ingestion Adapters"]
    NORM["Normalizer"]
    ANOM["Anomaly Detector"]
    INV["Invariant Runner (RO SQL / HTTP)"]
    EVD["Evidence Manager (Redacts)"]
    DB[("AURA-Ops MySQL (Metadata Only)")]

    M --> P
    M --> L
    M --> T
    M -.->|"RO Queries"| INV
    P --> ING
    L --> ING
    T --> ING
    ING --> NORM --> ANOM --> EVD
    INV --> EVD
    EVD -->|"Refs, Hashes, Scores"| DB
```

### 5.2 Incident Detection Sequence

```mermaid
sequenceDiagram
    participant Sched as Scheduler / Trigger
    participant Ing as Telemetry Ingestion
    participant Det as Anomaly Detector
    participant Inv as Invariant Runner
    participant Corr as Incident Correlator
    participant DB as AURA-Ops MySQL
    participant Aud as Audit Logger

    Sched->>Ing: Poll active profiles (PromQL/LogQL)
    Ing-->>Det: NormalizedSignal[] (or MISSING tag)
    Det-->>Corr: AnomalyEvent[] (score > threshold)
    Sched->>Inv: Run scheduled read-only invariants
    Inv-->>Corr: InvariantEvaluation (PASS/FAIL/ERROR)
    Corr->>Corr: Cluster by time window + dependency graph
    Corr->>DB: Create/enrich Incident (deduplicated)
    Corr->>Aud: Append INCIDENT_OPENED / ENRICHED
```

### 5.3 Active Diagnostic Probe Selection Sequence

```mermaid
sequenceDiagram
    participant RCA as RCA Engine
    participant Unc as Uncertainty Estimator
    participant Sel as Info-Gain Selector
    participant Reg as Probe Registry
    participant Pol as Safety Policy
    participant Exe as Read-Only Probe Executor
    participant Evd as Evidence Manager

    RCA->>Unc: Candidate scores -> P(C|E), H(C|E)
    loop While stopping criteria NOT met
        Sel->>Reg: List eligible read-only probes (within budget)
        Sel->>Sel: Compute Utility(q) = [H(C|E) - E[H(C|E,q)]] / Cost(q)
        alt max Utility(q) < tau_min OR budget exhausted OR H <= tau_H
            Sel-->>RCA: STOP(reason)
        else Execute q*
            Sel->>Pol: Verify read-only + target scope + rate limit
            Pol-->>Exe: PERMITTED
            Exe->>Exe: Run bounded probe (strict timeout)
            Exe-->>Evd: Redacted observation + external ref
            Evd->>Unc: Bayesian update -> P(C|E,o), new H
            Unc-->>RCA: Updated ranking + entropy delta
        end
    end
```

### 5.4 Behavioral Invariant Evaluation Sequence

```mermaid
sequenceDiagram
    participant Req as Scheduler / Operator / Verifier
    participant Run as Invariant Runner
    participant Reg as Invariant Registry
    participant Target as MyCineBook RO DB / API
    participant Evd as Evidence Manager
    participant DB as AURA-Ops MySQL

    Req->>Run: Evaluate invariant(s) (scope, incident_id)
    Run->>Reg: Load declarative rule (e.g., INV-1 SeatLock)
    Run->>Target: Execute SELECT-only SQL or GET probe (timeout 3s)
    alt Timeout or target unreachable
        Target-->>Run: Error
        Run->>DB: Persist status = ERROR / UNKNOWN
    else Query returns rows
        Target-->>Run: Violation count and redacted sample IDs
        Run->>DB: Persist InvariantEvaluation (PASS or FAIL)
        opt status == FAIL
            Run->>Evd: Record BEHAVIORAL_VIOLATION evidence
        end
    end
```

### 5.5 Safe Remediation and Post-Recovery Verification Sequence

```mermaid
sequenceDiagram
    participant RCA as RCA Engine
    participant Rem as Remediation Recommender
    participant Pol as Safety Policy Engine
    participant App as Approval Workflow
    participant Hum as Human Approver
    participant Adp as Execution Adapter (SIMULATED)
    participant Ver as Post-Recovery Verifier
    participant Aud as Audit Logger

    RCA->>Rem: Top candidate + confidence + evidence
    Rem-->>Pol: Allowlisted action proposal (idempotency_key)
    Pol->>Aud: Log POLICY_EVALUATED
    alt Disallowed / Unknown Action
        Pol-->>Aud: DENY -> Escalate to human
    else Requires Approval (default for MEDIUM+)
        Pol->>App: Create PENDING approval request
        Hum->>App: APPROVE (with rationale)
        App->>Aud: Log APPROVAL_GRANTED
    end
    App->>Adp: Execute action (SIMULATED or gated REAL, timeout)
    Adp->>Aud: Log EXECUTION_RESULT
    Adp->>Ver: Trigger verification suite
    Ver->>Ver: Check health + metric stability + invariants
    alt Verification PASSED
        Ver->>Aud: Log VERIFICATION_PASSED -> Incident RESOLVED
    else Verification FAILED
        Ver->>Adp: Execute registered rollback (if safe)
        Ver->>Aud: Log ROLLBACK + ESCALATED -> Alert Human
    end
```

---

## 6. Local Deployment Architecture (Staged Docker Compose Profiles)

```mermaid
flowchart TB
    subgraph Host["Windows 11 Host (~15.69 GB RAM / 7.602 GiB WSL2 Limit)"]
        subgraph P0["MyCineBook Stack (~2.62 GiB w/ OTel Agent)"]
            MY["cinebook-mysql (3307->3306)"]
            CB["7 Spring Boot Services (-Xmx256m/-Xmx320m) + frontend (:80)"]
        end

        subgraph P1["Profile: metrics (~84.6 MiB)"]
            PROM["aura-prometheus (127.0.0.1:9090, 3d/512MB)"]
            GRAF["aura-grafana (127.0.0.1:3000)"]
        end

        subgraph P2["Profile: logging (~114.3 MiB)"]
            LOKI["aura-loki (127.0.0.1:3100, 72h)"]
            ALLOY["aura-alloy (127.0.0.1:12345)"]
        end

        subgraph P3["Profile: tracing (~130.9 MiB)"]
            OTEL["aura-otel-collector (internal :4317/:4318)"]
            TEMPO["aura-tempo (127.0.0.1:3200, 24h)"]
        end

        subgraph P4["Planned Phases 4-8 (Not Yet Implemented)"]
            AURA["AURA-Ops FastAPI (:8000) + React (:5173) + Experiment Runner"]
        end
    end

    P0 --> P1 --> P2 --> P3
    P4 -.-> P0
```

---

## 7. Resource-Conscious Profile Plan (Measured & Budgeted)

> *Note:* Actual Phase 2–3 measurements on this host (**~15.69 GB RAM**, **`7.602 GiB` WSL2 ceiling**) are recorded in `docs/TESTING.md` & `docs/DEPLOYMENT.md`. Total measured runtime for all 15 containers (Stage 5) is **`~3,010.6 MiB`** (~2.94 GiB / 38.7% of WSL2 limit). The table below retains the 8 GB fallback guidance alongside verified local observability overhead.

| Profile | Included Components | Observed Extra RAM | Typical Use Case |
| :--- | :--- | :---: | :--- |
| **`core` (MyCineBook)** | MySQL `8.0` (`innodb_buffer_pool_size=128M`) + 7 Spring Boot containers + `frontend` | `~2,007.2 MiB` (baseline) / `~2,680.9 MiB` (w/ OTel Agent) | Day-to-day target runtime |
| **`metrics`** | Prometheus `v2.54.1` (3d/512MB, 15s scrape) + Grafana `11.2.2` | `+~84.6 MiB` (Stage 3 container pair) | Anomaly detection & Exp 1 (metrics-only) |
| **`logging`** | Loki `3.1.1` (72h retention) + Grafana Alloy `v1.5.1` | `+~114.3 MiB` (Stage 5 container pair) | Log correlation & Exp 2 (metrics+logs) |
| **`tracing`** | OTel Collector `0.114.0` (128 MiB limiter) + Tempo `2.6.1` (24h) | `+~130.9 MiB` (Stage 5 container pair) | Distributed trace RCA & Exp 3 |
| **`experiment`** | Python workload generator + controlled fault scripts *(Phase 11)* | On-demand | Reproducible benchmark runs |

**8 GB Fallback Rule:** Run at most `core` + `metrics` + (`logging` OR `tracing`) simultaneously, or cap CineBook services to the checkout critical path (`api-gateway`, `auth`, `catalog`, `booking`, `payment`, `mysql`). On this host (~15.69 GB RAM / 7.602 GiB WSL2), all 15 Phase 2–3 containers run together with `~4.6 GiB` WSL2 headroom.
