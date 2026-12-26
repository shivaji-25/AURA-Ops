# AURA-Ops — Diagnostic Safety & Eligibility (`DIAGNOSTIC_SAFETY.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/diagnostics/eligibility.py`

- **Positive allowlist only:** Arbitrary shell, SQL, PromQL, or LogQL execution is forbidden.
- **Pre-selection safety exclusions:** `PROBE_DISABLED`, `UNSAFE_NOT_READ_ONLY`, `INSUFFICIENT_PERMISSION`, `SOURCE_UNAVAILABLE:*`, `NO_EXPORTER_FOR_SERVICE` (`frontend`, `mysql-db`), `DUPLICATE_FRESH_EVIDENCE`, `IN_COOLDOWN`, `BUDGET_EXCEEDED`, `TIME_BUDGET_EXCEEDED`.
- **RBAC:** `GET` endpoints require `VIEWER+` and never execute probes or mutate state; `POST /evaluate` and `POST /run` require `OPERATOR+`.
- **Redaction:** Every probe summary passes through `redact_text()` before persistence in `evidence_references` and `probe_executions`.
- **No automated remediation:** Probe execution is strictly read-only.
