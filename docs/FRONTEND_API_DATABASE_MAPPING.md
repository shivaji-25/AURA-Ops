# AURA-Ops End-to-End Frontend → API → Database Mapping (All 13 Modules)

| # | Module | Frontend Component | API Endpoint(s) | Primary DB / Telemetry Source | Consistency Status |
|---|---|---|---|---|---|
| 01 | **System Overview** | `OverviewPage` (`MonitoringPages.jsx`) | `GET /health`, `/services`, `/incidents`, `/anomalies`, `/invariants/summary`, `/approvals`, `/telemetry/overview` | `services` (`9`), `incidents` (`58`), `anomalies` (`48`), `behavioral_invariants` (`11`), Prometheus/Grafana/Loki/Tempo | VERIFIED |
| 02 | **Service Health** | `ServiceHealthPage` (`MonitoringPages.jsx`) | `GET /api/v1/services`, `/services/graph` | `services` (`7` UP, `2` UNKNOWN) | VERIFIED |
| 03 | **Incident Monitoring** | `IncidentsPage` (`MonitoringPages.jsx`) | `GET /api/v1/incidents` | `incidents` (`58` OPEN) | VERIFIED |
| 04 | **Anomaly Timeline** | `AnomaliesPage` (`MonitoringPages.jsx`) | `GET /api/v1/anomalies`, `/detection/models` | `anomalies` (`48`) | VERIFIED |
| 05 | **Root-Cause Analysis** | `RcaPage` (`DiagnosisPages.jsx`) | `GET /api/v1/rca/incidents/{id}`, `POST /rca/analyze/{id}` | `rca_analyses` (`85`), `root_cause_candidates` (`3,053`) | VERIFIED |
| 06 | **Evidence Explorer** | `EvidencePage` (`DiagnosisPages.jsx`) | `GET /api/v1/incidents/{id}/evidence` | `evidence_references` (`132`) | VERIFIED |
| 07 | **Active Diagnostics** | `DiagnosticsPage` (`DiagnosisPages.jsx`) | `GET /api/v1/diagnostics/probes`, `/incidents/{id}/history`, `/sessions/{sid}` | `diagnostic_sessions` (`17`), `probe_executions` (`34`) | VERIFIED |
| 08 | **Behavioral Validation** | `InvariantsPage` (`DiagnosisPages.jsx`) | `GET /api/v1/invariants`, `/summary`, `/evaluations`, `POST /evaluate*` | `behavioral_invariants` (`11`), `invariant_evaluations` (`319`), `aura_ops_ro_views.*` | VERIFIED |
| 09 | **Recommendations** | `RecommendationsPage` (`RemediationPages.jsx`) | `GET /api/v1/remediation/actions`, `/recommendations`, `POST /simulate/{id}` | `remediation_actions` (`14`) (`SIMULATION_ONLY`) | VERIFIED |
| 10 | **Approval Center** | `ApprovalsPage` (`RemediationPages.jsx`) | `GET /api/v1/approvals`, `POST /approvals/{id}/approve|reject` | `recovery_approvals` (`14` APPROVED) | VERIFIED |
| 11 | **Recovery Verification** | `VerificationPage` (`RemediationPages.jsx`) | `GET /api/v1/remediation/history/{id}` | `recovery_executions` (`13`), `recovery_verifications` (`13`) | VERIFIED |
| 12 | **Audit History** | `AuditPage` (`RemediationPages.jsx`) | `GET /api/v1/audit`, `/audit/verify` | `audit_events` (`612`, pre-fix fork at `548`) | VERIFIED (fork noted) |
| 13 | **User Management** | `UsersPage` (`UsersPage.jsx`) | `GET /api/v1/users`, `POST /users`, `PATCH /users/{id}` | `aura_ops_users` (`1` ADMIN), `revoked_tokens` (`0`) | VERIFIED |
