# AURA-Ops — REST API Specification (`API_SPECIFICATION.md`)

> **Status:** Phase 1 — Proposed API Contract (**Not implemented yet**)  
> **Base Path (Proposed):** `/api/v1` (except `/health`)  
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

## 3. `/api/v1/services`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/services` | List registered `MyCineBook` services + health status | `VIEWER+` | Resp: `{ items: ServiceDto[] }` (`service_id`, `name`, `port`, `service_type`, `criticality_tier`, `health_status`, `last_seen_at`) | `200`, `401` |
| `GET` | `/api/v1/services/graph` | Retrieve directed service dependency graph (nodes + edges) | `VIEWER+` | Resp: `{ nodes: [...], edges: [{ source, target, protocol, auth_mode, is_optional }] }` | `200`, `401` |
| `GET` | `/api/v1/services/{service_id}` | Single service detail + upstream/downstream neighbors | `VIEWER+` | Resp: `ServiceDetailDto` | `200`, `404` |
| `PATCH` | `/api/v1/services/{service_id}` | Update criticality tier or metadata | `ADMIN` | Req: `{ criticality_tier?, is_internal_only? }` | `200`, `403`, `404`, `422` |

---

## 4. `/api/v1/telemetry`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/telemetry/status` | Check which observability profiles are active | `VIEWER+` | Resp: `{ prometheus: "UP|DOWN", loki: "UP|DOWN", tempo: "UP|DISABLED" }` | `200` |
| `POST` | `/api/v1/telemetry/query` | Run bounded, normalized read-only query against Prom/Loki/Tempo | `OPERATOR+` | Req: `{ source: "prometheus|loki|tempo", query_template_id, params: {}, start_utc, end_utc }` (no arbitrary raw injections; template-validated). Resp: `{ signals: NormalizedSignal[], external_ref, source_available }` | `200`, `400`, `422`, `503` |

---

## 5. `/api/v1/anomalies`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/anomalies` | List detected anomalies (filter by `service_id`, `incident_id`, `severity`, `from`, `to`) | `VIEWER+` | Resp: paginated `AnomalyDto[]` | `200`, `422` |
| `POST` | `/api/v1/anomalies/detect` | Trigger anomaly detection sweep on demand | `OPERATOR+` | Req: `{ service_ids?: int[], window_minutes: 1..120, detector: "zscore|ewma|threshold|iforest" }`. Resp: `{ detected_count, anomalies: AnomalyDto[], unavailable_sources: [] }` | `200`, `403`, `422` |

---

## 6. `/api/v1/incidents`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/incidents` | List incidents (filter by `status`, `severity`, `primary_service_id`, `run_id`) | `VIEWER+` | Resp: paginated `IncidentSummaryDto[]` | `200` |
| `POST` | `/api/v1/incidents` | Open manual/experiment incident (or auto-correlated internally) | `OPERATOR+` | Req: `{ title, severity, primary_service_id?, is_baseline_known?, run_id? }`. Header: `Idempotency-Key`. Resp: `IncidentDetailDto` | `201`, `409`, `422` |
| `GET` | `/api/v1/incidents/{incident_id}` | Full incident detail incl. status, entropy, top candidate, counts | `VIEWER+` | Resp: `IncidentDetailDto` | `200`, `404` |
| `PATCH` | `/api/v1/incidents/{incident_id}/status` | Validated lifecycle transition (e.g., `OPEN→INVESTIGATING`, `→ESCALATED`, `→CLOSED`) | `OPERATOR+` | Req: `{ target_status, rationale }` (`RESOLVED` requires passed verification record unless `ADMIN` override with audit) | `200`, `403`, `409`, `422` |

---

## 7. `/api/v1/rca`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/rca/{incident_id}/analyze` | Run interpretable RCA scoring + uncertainty estimation | `OPERATOR+` | Req: `{ weights?: {...}, temperature?: float }`. Resp: `{ iteration_no, entropy, top_confidence, candidates: RootCauseCandidateDto[] }` | `200`, `404`, `422` |
| `GET` | `/api/v1/rca/{incident_id}/candidates` | Get ranked candidates, score breakdown & causal status (optional `?iteration_no=`) | `VIEWER+` | Resp: `{ entropy_history: [], candidates: [{ cause_code, service_name, probability, raw_score, causal_status, score_breakdown, supporting_evidence_ids, contradicting_evidence_ids, missing_evidence_ids }] }` | `200`, `404` |

---

## 8. `/api/v1/evidence`

| Method | Path | Purpose | Role | Request / Response Summary | Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/evidence` | List redacted evidence references (filter by `incident_id`, `candidate_id`, `stance`, `source_type`) | `VIEWER+` | Resp: paginated `EvidenceDto[]` (`external_ref`, `payload_hash`, `summary_redacted`, `stance`, `is_available`) | `200` |
| `GET` | `/api/v1/evidence/{evidence_id}` | Single evidence record detail | `VIEWER+` | Resp: `EvidenceDto` | `200`, `404` |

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
