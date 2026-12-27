# AURA-Ops — REST API Specification (`API_SPECIFICATION.md`)

> **Status:** Implemented & Live Verified (`104` operations: `82 GET`, `18 POST`, `4 PATCH` across `15` OpenAPI tags; `http://127.0.0.1:8000/docs`, `50 -> 1` generic JSON schema, standardized `StarletteHTTPException` envelopes on `401/403/404/405/422`; active operational incident parity `23 == 23 == 23`). See [BACKEND_COMPLETE_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/BACKEND_COMPLETE_AUDIT.md) and [SWAGGER_API_AUDIT.md](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/docs/SWAGGER_API_AUDIT.md).  
> **Base Path:** `/api/v1` (except `/health`, `/health/live`, `/`, `/favicon.ico`)  
> **Distinction Notice:** Every endpoint below belongs to the **proposed AURA-Ops FastAPI backend (`:8000`)**. Existing **verified `MyCineBook` endpoints** (`:8080`–`:8086`) are documented separately in `docs/CINEBOOK_SERVICE_INVENTORY.md` §3 and summarized in §14 below so the two API surfaces are never confused.

---

## 1. Common Conventions & Error Format

- **Authentication:** `Authorization: Bearer <aura_ops_jwt>` (separate secret/issuer from `MyCineBook`). Public only for `/health`.
- **Idempotency:** Mutating trigger endpoints require `Idempotency-Key` header (UUIDv4, 16–128 chars). Duplicate keys return the original result (`200`) or `409 Conflict` if in-flight.
- **Standard Success Envelope:** JSON object or `{ "items": [...], "total": int, "limit": int, "offset": int }` for paginated lists.
- **Standard Error Response Format:**
```json
{
  "error": {
    "code": "POLICY_DENIED",
    "message": "Action is not in the remediation allowlist.",
    "details": {},
    "request_id": "req-01j9x..."
  }
}
```
- **Common Status Codes:** `400` Bad Request / Validation, `401` Unauthorized, `403` Forbidden (RBAC / Policy), `404` Not Found, `409` Conflict / Idempotency mismatch, `422` Unprocessable Entity (Pydantic), `429` Rate Limited, `502`/`503` External Observability Source Unavailable.

---

## 2. `/health`

| Method | Path | Purpose | Auth | Response (`200`) | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | AURA-Ops backend liveness & dependency readiness | Public | `{ "status": "ok", "version": "0.1.0", "dependencies": { "mysql": "ok|down", "prometheus": "ok|unavailable", "loki": "ok|unavailable", "tempo": "ok|disabled" } }` | `200`, `503` |

---

## 3. `/api/v1/overview` (Module 01 — System Overview)

| Method | Path | Purpose | Role | Response (`200`) | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/overview/summary` | Lightweight SQL-aggregate KPIs + live health counts + dependencies (`SIMULATION_ONLY`) | `VIEWER+` | `{ checked_at, services, incidents, anomalies, invariants, approvals, remediation, dependencies, prometheus_available, mysql_available, snapshot_at }` | `200`, `401` |
| `GET` | `/api/v1/overview/activity` | Latest incidents, anomalies, and pending approvals (with joined service & remediation metadata) | `VIEWER+` | `{ checked_at, recent_incidents[], recent_anomalies[], pending_approvals[], totals }` | `200`, `401` |

---

## 3b. `/api/v1/services`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/services` | List registered `MyCineBook` services + health status | `VIEWER+` | Resp: `{ items: ServiceDto[] }` (`service_id`, `name`, `port`, `service_type`, `criticality_tier`, `health_status`, `last_seen_at`) | `200`, `401` |
| `GET` | `/api/v1/services/health/live` | Lightweight cached real-time service health snapshot (no per-browser upstream queries) | `VIEWER+` | Resp: `{ counts, prometheus_available, mysql_available, monitoring_available, snapshot_at, poll_interval_sec, failure_threshold, recovery_threshold, stale_after_sec, items[], dependencies, impact_map, recent_transitions[], open_availability_incidents, monitor }` | `200`, `401` |
| `GET` | `/api/v1/services/health/summary` | Dynamic Service Health summary with grouped Prometheus metrics and freshness | `VIEWER+` | Resp: `{ counts, prometheus_available, checked_at, grafana_url, items[] }` | `200`, `401` |
| `GET` | `/api/v1/services/graph` | Retrieve directed service dependency graph (nodes + edges) | `VIEWER+` | Resp: `{ nodes: [...], edges: [{ source, target, protocol, auth_mode, is_optional }] }` | `200`, `401` |
| `GET` | `/api/v1/services/{service_id}/health` | Lightweight single-service live health snapshot + `potential_impact` | `VIEWER+` | Resp: `{ service_id, service_name, snapshot_at, prometheus_available, health, potential_impact }` | `200`, `401`, `404` |
| `GET` | `/api/v1/services/{service_id}/history` | Real persisted `SERVICE_HEALTH_CHANGED` transitions (`SCRAPE_AVAILABILITY`) | `VIEWER+` | Resp: `{ service_id, service_name, label, current_status, last_seen_at, transitions[], note }` | `200`, `401`, `404` |
| `GET` | `/api/v1/services/{service_id}/details` | Full 8-tab Service Health detail payload | `VIEWER+` | Resp: `{ service, health_live, dependency_health, window_minutes, step_sec, grafana_url, series, incidents, anomalies, logs, traces, health_history, scrape_availability_history }` | `200`, `401`, `404` |
| `GET` | `/api/v1/services/{service_id}` | Single service detail + upstream/downstream neighbors | `VIEWER+` | Resp: `ServiceDetailDto` | `200`, `404` |
| `PATCH` | `/api/v1/services/{service_id}` | Update criticality tier or metadata | `ADMIN` | Req: `{ criticality_tier?, is_internal_only? }` | `200`, `403`, `404`, `422` |

---

## 4. `/api/v1/telemetry`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/telemetry/status` | Check which observability profiles are active | `VIEWER+` | Resp: `{ prometheus: "UP|DOWN", loki: "UP|DOWN", tempo: "UP|DISABLED" }` | `200` |
| `POST` | `/api/v1/telemetry/query` | Run bounded, normalized read-only query against Prom/Loki/Tempo | `OPERATOR+` | Req: `{ source: "prometheus|loki|tempo", query_template_id, params: {}, start_utc, end_utc }` (no arbitrary raw injections; template-validated). Resp: `{ signals: NormalizedSignal[], external_ref, source_available }` | `200`, `400`, `422`, `503` |

---

## 5. `/api/v1/anomalies` & `/api/v1/detection` (Module 04 — Anomaly Timeline)

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/anomalies/analytics` | Full-dataset KPIs & chart aggregations (supports same filters as list) | `VIEWER+` | `{ total, critical, high, medium, low, affected_services, linked_to_incidents, unlinked, behavioral_count, operational_count, by_severity, by_detector, by_signal_type, by_service[], by_metric[], trend[], signal_breakdown[], incident_association[] }` | `200`, `401` |
| `GET` | `/api/v1/anomalies/timeline` | Allowlisted Prometheus time-series (gaps preserved) + DB anomaly markers + Grafana deep link | `VIEWER+` | Params: `service`, `metric_key`, `window_minutes` (1..10080). Resp: `{ service, metric_key, unit, window_minutes, step_sec, source_available, points[], markers[], grafana_url }` | `200`, `400`, `401` |
| `GET` | `/api/v1/anomalies/export` | Export filtered anomalies as formula-injection-safe CSV | `VIEWER+` | `text/csv; charset=utf-8` attachment | `200`, `401` |
| `GET` | `/api/v1/anomalies/summary` | Legacy compact anomaly summary counts | `VIEWER+` | `{ total, by_severity, by_detector, ... }` | `200`, `401` |
| `GET` | `/api/v1/anomalies` | List anomalies with `service_name` enrichment (filters: `service_id`, `incident_id`, `severity`, `detector_name`, `signal_type`, `metric_or_event_key`, `has_incident`, `q`, `from`, `to`, `sort_by`, `sort_dir`) | `VIEWER+` | Resp: paginated `AnomalyDto[]` | `200`, `401`, `422` |
| `GET` | `/api/v1/anomalies/service/{service_id}` | List anomalies for a single service (`service_name` enriched) | `VIEWER+` | Resp: paginated `AnomalyDto[]` | `200`, `401`, `404` |
| `GET` | `/api/v1/anomalies/{anomaly_id}/details` | Investigation drawer payload (deviation, linked incident/evidence/RCA, bounded redacted Loki logs, Tempo traces, Grafana link) | `VIEWER+` | `{ anomaly, deviation, incident, evidence[], rca, logs[], traces[], grafana_url }` | `200`, `401`, `404` |
| `GET` | `/api/v1/anomalies/{anomaly_id}` | Single anomaly record detail | `VIEWER+` | Resp: `AnomalyDto` | `200`, `401`, `404` |
| `GET` | `/api/v1/detection/status` | Anomaly detection engine & scheduler status | `VIEWER+` | `{ scheduler_enabled, last_run_at, ... }` | `200`, `401` |
| `GET` | `/api/v1/detection/models` | Isolation Forest model readiness per service | `VIEWER+` | `{ models: [...] }` (`READY` / `MODEL_NOT_READY`) | `200`, `401` |
| `GET` | `/api/v1/detection/baselines` | Rolling statistical baselines per service & metric | `VIEWER+` | `{ baselines: [...] }` | `200`, `401` |
| `POST` | `/api/v1/detection/run` | Trigger anomaly detection sweep on demand | `OPERATOR+` | Resp: `{ detected_count, anomalies, ... }` | `200`, `401`, `403` |
| `POST` | `/api/v1/detection/train` | Train Isolation Forest models on real telemetry | `ADMIN` | Resp: training summary per service | `200`, `401`, `403` |

---

## 6. `/api/v1/incidents`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/incidents/summary` | Full-dataset incident KPI summary & chart distributions (filters match `GET /incidents`) | `VIEWER+` | `{ total, open, critical, investigating, resolved, mttr_seconds, by_status, by_severity, by_source, by_service[], trend[], resolution_trend[], open_vs_resolved[] }` | `200`, `401` |
| `GET` | `/api/v1/incidents/export` | Export filtered incidents as CSV (formula-injection safe) | `VIEWER+` | `text/csv` attachment `aura-ops-incidents.csv` | `200`, `401` |
| `GET` | `/api/v1/incidents` | List enriched incidents (filter by `status`, `severity`, `primary_service_id`, `source`, `run_id`, `q`, `start_utc`, `end_utc`, `sort_by`, `sort_dir`) | `VIEWER+` | Resp: paginated enriched rows (`service_name`, `category`, `duration_seconds`, `evidence_count`, `has_rca`) | `200` |
| `GET` | `/api/v1/incidents/{incident_id}/timeline` | Chronological incident timeline from audit events | `VIEWER+` | `{ incident_id, incident_key, events[] }` | `200`, `404` |
| `GET` | `/api/v1/incidents/{incident_id}/details` | Full 13-tab incident context payload | `VIEWER+` | `{ incident, grafana_url, timeline[], anomalies[], evidence[], rca_analyses[], diagnostic_sessions[], invariant_evaluations[], recommendations[], approvals[], verifications[], audit_events[] }` | `200`, `404` |
| `GET` | `/api/v1/incidents/{incident_id}/telemetry` | On-demand Prometheus metrics, redacted Loki logs, Tempo traces, and Grafana Explore links | `VIEWER+` | `{ incident_id, service_name, window, metrics, logs, traces, grafana_links }` | `200`, `401`, `404` |
| `POST` | `/api/v1/incidents` | Open manual/experiment incident (or auto-correlated internally) | `OPERATOR+` | Req: `{ title, severity, primary_service_id?, is_baseline_known?, run_id? }`. Header: `Idempotency-Key`. Resp: `IncidentDetailDto` | `201`, `409`, `422` |
| `GET` | `/api/v1/incidents/{incident_id}` | Full incident detail incl. status, entropy, top candidate, counts | `VIEWER+` | Resp: `IncidentDetailDto` | `200`, `404` |
| `PATCH` | `/api/v1/incidents/{incident_id}/status` | Validated lifecycle transition (e.g., `OPEN→INVESTIGATING`, `→ESCALATED`, `→CLOSED`) | `OPERATOR+` | Req: `{ target_status, rationale }` (`RESOLVED` requires passed verification record unless `ADMIN` override with audit) | `200`, `403`, `409`, `422` |

---

## 7. `/api/v1/rca` (Module 05 — Root-Cause Analysis)

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/rca/summary` | Full-dataset KPIs across all persisted RCA runs & candidates | `VIEWER+` | `{ total_analyses, incidents_analyzed, completed_analyses, inconclusive_analyses, insufficient_evidence_analyses, avg_duration_ms, total_candidates, tied_candidates, available_evidence_count, by_status, by_ranking_version }` | `200`, `401` |
| `GET` | `/api/v1/rca/incidents` | Paginated incident selector enriched with anomaly/evidence counts and latest RCA status | `VIEWER+` | Params: `q`, `service_id`, `severity`, `status`, `start_utc`, `end_utc`, `limit`, `offset`. Resp: `{ items[], total, limit, offset }` | `200`, `401` |
| `GET` | `/api/v1/rca/compare` | Side-by-side rank/score/evidence diff between two persisted RCA runs | `VIEWER+` | Params: `base_id`, `target_id`. Resp: `{ base, target, diffs[] }` | `200`, `401`, `404` |
| `POST` | `/api/v1/rca/analyze/{incident_id}` | Execute deterministic evidence-supported RCA (concurrency-safe iteration lock) | `OPERATOR+` | Req: `{ pre_minutes, incident_minutes, post_minutes, mode, max_hops }`. Resp: `RcaFullResponse` | `200`, `401`, `403`, `404`, `409` |
| `GET` | `/api/v1/rca/incidents/{incident_id}/context` | Full read-only dashboard bundle (incident, analysis, enriched candidates, history, evidence by stance, diagnostic entropy summary, invariants, recommendations, 9n/18e graph, Grafana deep link) | `VIEWER+` | Never triggers a new RCA run | `200`, `401`, `404` |
| `GET` | `/api/v1/rca/incidents/{incident_id}` | Latest RCA run & enriched candidates (`service_name`, `hop_distance`, `is_dependency_only`, `belief_provenance`) | `VIEWER+` | Resp: `RcaFullResponse` | `200`, `401`, `404` |
| `GET` | `/api/v1/rca/incidents/{incident_id}/candidates` | Ranked candidates for latest RCA run | `VIEWER+` | Resp: `RootCauseCandidateDto[]` | `200`, `401`, `404` |
| `GET` | `/api/v1/rca/incidents/{incident_id}/evidence` | Classified supporting/contradicting/missing evidence per candidate | `VIEWER+` | `{ analysis_id, incident_id, candidates[] }` | `200`, `401`, `404` |
| `GET` | `/api/v1/rca/incidents/{incident_id}/history` | Paginated versioned RCA runs for an incident | `VIEWER+` | Resp: `PaginatedResponse[RcaAnalysisDto]` | `200`, `401` |
| `GET` | `/api/v1/rca/analyses/{analysis_id}/export` | Export sanitized RCA report (`json` or formula-safe `csv`) | `VIEWER+` | Attachment `aura-ops-{analysis_id}.{ext}` | `200`, `401`, `404` |
| `GET` | `/api/v1/rca/analyses/{analysis_id}` | Retrieve a specific historical RCA run | `VIEWER+` | Resp: `RcaFullResponse` | `200`, `401`, `404` |

---

## 8. `/api/v1/evidence` (Module 06 — Evidence Explorer)

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/evidence/summary` | Full-dataset evidence KPIs & distributions (supports same filters as list) | `VIEWER+` | `{ total, available_count, unavailable_count, with_trace_id_count, metric_count, log_count, trace_count, invariant_count, probe_count, supporting_count, contradicting_count, missing_count, neutral_count, by_source_type, by_stance, by_external_system, by_quality, by_service[], trend[], operational_vs_behavioral[] }` | `200`, `401` |
| `GET` | `/api/v1/evidence/timeline` | Unified chronological timeline across evidence, anomalies, invariants, probes, RCA runs, and simulated recovery verifications | `VIEWER+` | Params: `incident_id?`, `limit`. Resp: `{ incident_id, count, events[] }` | `200`, `401` |
| `GET` | `/api/v1/evidence/recovery-verification` | Simulated recovery verification evidence (tagged `SIMULATION_ONLY`) | `VIEWER+` | Params: `incident_id?`, `limit`. Resp: `{ mode: "SIMULATION_ONLY", count, items[] }` | `200`, `401` |
| `GET` | `/api/v1/evidence/correlate/trace/{trace_id}` | Correlate DB evidence, live Tempo span tree, and redacted Loki logs by hex `trace_id` | `VIEWER+` | `{ trace_id, evidence_count, db_evidence[], tempo_available, trace, loki_available, correlated_logs[], grafana_links }` | `200`, `400`, `401` |
| `GET` | `/api/v1/evidence/export` | Export filtered evidence as formula-injection-safe CSV | `VIEWER+` | `text/csv; charset=utf-8` attachment `aura-ops-evidence.csv` | `200`, `401` |
| `POST` | `/api/v1/evidence` | Register redacted evidence reference (concurrency-safe `uk_evidence_incident_hash` dedup) | `OPERATOR+` | Resp: `EvidenceDto` (`201` created, `200` duplicate) | `200`, `201`, `401`, `403`, `404` |
| `GET` | `/api/v1/evidence` | List redacted evidence references enriched with `service_name` (filters: `incident_id`, `service_id`, `source_type`, `external_system`, `stance`, `data_quality_status`, `is_available`, `trace_id`, `q`, `from_utc`, `to_utc`, `sort_by`, `sort_dir`) | `VIEWER+` | Resp: paginated `EvidenceDto[]` | `200`, `401` |
| `GET` | `/api/v1/evidence/{evidence_id}/details` | Detail bundle with availability state, JSON-encoded Grafana/Loki/Tempo deep links, and trace siblings | `VIEWER+` | `{ evidence, availability_state, grafana_links, related_by_trace[] }` | `200`, `401`, `404` |
| `GET` | `/api/v1/evidence/{evidence_id}` | Single evidence record detail (`service_name` enriched) | `VIEWER+` | Resp: `EvidenceDto` | `200`, `401`, `404` |

---

## 9. `/api/v1/diagnostics` (Active Observability)

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/diagnostics/probes` | List registered read-only diagnostic probes & costs | `VIEWER+` | Resp: `{ items: ProbeDto[] }` | `200` |
| `POST` | `/api/v1/diagnostics/probes` | Register a validated read-only probe | `ADMIN` | Req: `ProbeCreateDto` (`is_read_only` MUST be `true`, `cost_weight > 0`, valid `parameter_schema` & `outcome_likelihoods`) | `201`, `400`, `409`, `422` |
| `POST` | `/api/v1/diagnostics/{incident_id}/recommend` | Compute `Utility(q)` ranking & stopping decision without executing | `OPERATOR+` | Req: `{ policy: "UNCERTAINTY_GUIDED|FIXED_SEQUENCE", budget_remaining: float }`. Resp: `{ stop: bool, stop_reason?, ranked_probes: [{ probe_code, expected_ig, cost, utility }] }` | `200`, `404` |
| `POST` | `/api/v1/diagnostics/{incident_id}/execute` | Execute a selected allowlisted read-only probe & perform Bayesian update | `OPERATOR+` | Req: `{ probe_code, params: {}, policy }`. Header: `Idempotency-Key`. Resp: `{ execution_id, outcome_label, entropy_before, entropy_after, updated_candidates: [...] }` | `200`, `403`, `404`, `409`, `429`, `504` |
| `GET` | `/api/v1/diagnostics/{incident_id}/executions` | History of probes executed for an incident | `VIEWER+` | Resp: `{ items: ProbeExecutionDto[] }` | `200`, `404` |

---

## 10. `/api/v1/invariants`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/invariants` | List behavioral invariant definitions (`INV-1..11`) | `VIEWER+` | Resp: `{ items: InvariantDto[] }` | `200` |
| `POST` | `/api/v1/invariants` | Register/version a read-only invariant definition | `ADMIN` | Req: `InvariantCreateDto` (`adapter_type`: `SQL_READONLY|HTTP_GET|COMPOSITE`, validated read-only spec) | `201`, `400`, `422` |
| `POST` | `/api/v1/invariants/{invariant_code}/evaluate` | Evaluate single invariant (optionally link to `incident_id`) | `OPERATOR+` | Req: `{ incident_id?: int }`. Resp: `InvariantEvalDto` (`PASS|FAIL|UNKNOWN|ERROR`, `violation_count`, `redacted_sample_refs`) | `200`, `404`, `504` |
| `POST` | `/api/v1/invariants/evaluate-all` | Run all enabled invariants (e.g., sweep or experiment checkpoint) | `OPERATOR+` | Req: `{ include_baseline_known?: bool }`. Resp: `{ results: InvariantEvalDto[] }` | `200` |
| `GET` | `/api/v1/invariants/evaluations` | Evaluation history (filter by `invariant_code`, `incident_id`, `status`) | `VIEWER+` | Resp: paginated `InvariantEvalDto[]` | `200` |

---

## 11. `/api/v1/remediation`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/remediation/allowlist` | View allowed remediation action codes, risk tiers & modes | `VIEWER+` | Resp: `{ items: AllowlistActionDto[] }` | `200` |
| `POST` | `/api/v1/remediation/{incident_id}/recommend` | Recommend allowlisted action(s) + evaluate safety policy | `OPERATOR+` | Req: `{ candidate_id?: int }`. Resp: `{ proposals: RemediationActionDto[] }` (includes `policy_decision`: `ALLOW_AUTO|REQUIRE_APPROVAL|DENY`) | `200`, `404` |
| `POST` | `/api/v1/remediation/{action_id}/execute` | Execute an **approved** (or `ALLOW_AUTO`) action (`SIMULATED` default) | `OPERATOR+` | Header: `Idempotency-Key`. Rejects unapproved (`403`) or non-allowlisted (`403`). Resp: `RecoveryExecutionDto` | `200`, `403`, `404`, `409`, `429` |
| `POST` | `/api/v1/remediation/{rec_execution_id}/rollback` | Execute registered rollback action for a prior execution | `APPROVER+` | Header: `Idempotency-Key`. Req: `{ rationale }`. Resp: `RecoveryExecutionDto` | `200`, `403`, `404`, `409` |

---

## 12. `/api/v1/approvals`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/approvals` | List approval requests (filter by `status`: `PENDING|APPROVED|REJECTED|EXPIRED`) | `VIEWER+` | Resp: paginated `ApprovalDto[]` | `200` |
| `POST` | `/api/v1/approvals/{approval_id}/decide` | Approve or reject a pending remediation request | `APPROVER+` | Req: `{ decision: "APPROVED|REJECTED", rationale }`. Rejects expired (`409`) or self-approval if policy forbids (`403`) | `200`, `403`, `404`, `409`, `422` |

---

## 13. `/api/v1/verification` & `/api/v1/audit`

### `/api/v1/verification`
| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/verification/{rec_execution_id}/run` | Run post-recovery verification (health + metrics + invariants) | `OPERATOR+` | Header: `Idempotency-Key`. Resp: `VerificationDto` (`PASSED|FAILED|INCONCLUSIVE`, breakdown) | `200`, `404`, `504` |
| `GET` | `/api/v1/verification` | List verification records (filter by `incident_id`, `status`) | `VIEWER+` | Resp: paginated `VerificationDto[]` | `200` |

### `/api/v1/audit`
| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/audit` | Query immutable append-only audit log (`incident_id`, `event_type`, `actor_id`, `from`, `to`) | `VIEWER+` | Resp: paginated `AuditEventDto[]` (redacted, includes `event_hash` / `prev_hash`) | `200` |
| `GET` | `/api/v1/audit/verify-chain` | Verify SHA-256 hash chain integrity across audit records | `ADMIN` | Resp: `{ intact: bool, checked_count: int, first_broken_id?: int }` | `200`, `403` |

---

## 14. Existing Verified `MyCineBook` Endpoints (Reference Only — Not AURA-Ops)

AURA-Ops does **not** implement or modify these; it only consumes select unauthenticated/read-only endpoints (full list in `docs/CINEBOOK_SERVICE_INVENTORY.md` §3):
- `api-gateway` (`:8080`): routes `/api/auth/**`, `/api/catalog/**`, `/api/bookings/**` (blocks `/internal/`), `/api/payments/**`, `/api/admin/**`.
- Safe read-only candidate probe targets: `GET :8082/api/catalog/theaters`, `GET :8082/api/catalog/movies/featured`, `GET :8083/api/bookings/booked-seats?showtimeId=`, `GET :8083/api/bookings/movies/{movieId}/reviews`, `GET :8080/api/bookings/internal/active-count` (expects `404` for `INV-6`).
- Future (requires Phase 2 approval): `/actuator/health` and `/actuator/prometheus` on ports `8080`–`8086`.


---

## Phase 13 Addendum — Core Incident Notification & Recovery Workflow Endpoints (`[0.13.0]`, `113` OpenAPI ops)

| Method & Path | Role | Typed Schema | Purpose / Side Effects |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/notifications` | `VIEWER+` | `NotificationListResponse` | Paginated persistent alerts (`unread_only`, `severity`, `incident_id`, `event_type`); returns `storage_mode: MIGRATION_PENDING` if `0009` unapplied. Read-only. |
| `GET /api/v1/notifications/summary` | `VIEWER+` | `NotificationSummaryResponse` | Top-bar unread count, critical/high unread, escalated count, pending retries, pending approvals, latest `8` alerts. Read-only. |
| `POST /api/v1/notifications/{notification_id}/acknowledge` | `OPERATOR+` | `NotificationItemDto` | Sets `acknowledged_by` from session + audits `NOTIFICATION_ACKNOWLEDGED`. Does **not** approve recovery or close incident. |
| `POST /api/v1/notifications/retry-pending` | `ADMIN` | `RetryPendingResponse` | Bounded retry sweep over due `next_retry_at` deliveries (backoff up to `max_attempts`). |
| `POST /api/v1/notifications/escalate-critical` | `ADMIN` | `EscalateCriticalResponse` | Emits `UNACK_ESCALATED` alerts for unacknowledged `CRITICAL` alerts past `NOTIFICATION_ESCALATION_MINUTES`. |
| `GET /api/v1/workflow/automation/status` | `VIEWER+` | `AutomationStatusResponse` | Returns `SIMULATION_ONLY`, kill-switch state, standing-approved LOW-risk actions, `email_mode`, SLA & retry caps. Read-only. |
| `POST /api/v1/workflow/automation/toggle` | `ADMIN` | `AutomationStatusResponse` | Emergency server-side enable/disable of LOW-risk auto-simulation; audited (`AUTOMATION_TOGGLED`). |
| `POST /api/v1/workflow/incidents/{incident_id}/orchestrate` | `OPERATOR+` | `OrchestrateResponse` | Runs Detect → Severity → Immediate Alert (pre-RCA) → RCA → Optional Diagnostics → Recommendation → Eligible LOW-risk `SIMULATION_ONLY` auto-run → Verify/Escalate → Audit (`resolves_real_incident=False`). |
| `POST /api/v1/approvals/{approval_id}/request-investigation` | `APPROVER`/`ADMIN` | `RecoveryApprovalDto` | Declines premature approval (`[INVESTIGATION_REQUESTED]`) and returns incident to `INVESTIGATING`. |
