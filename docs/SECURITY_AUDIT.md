# AURA-Ops — Security Audit (`SECURITY_AUDIT.md`)

> **Date:** 2026-12-25 | **Rule:** Zero secrets, JWTs, or credentials inspected or printed.

## 1. Verified Strong Controls ✅

- **Least-Privilege MySQL Isolation:** `aura_ops_app` holds `17` grants strictly within `aura_ops.*`, **`0` `cinebook_*` grants**, and live `SELECT 1 FROM cinebook_booking.booking` throws `OperationalError`.
- **Append-Only Audit Trail:** `audit_events` grants are `SELECT, INSERT` only; SHA-256 chain intact across all **`146` rows** (`first_broken_id=None`).
- **API Authentication Coverage:** `64/66` FastAPI operations require `HTTPBearer` JWT validation (`HS256`, strict `iss`/`aud`/`exp`); only `GET /health` and `GET /health/live` are public.
- **Remediation Safety:** Strict `SIMULATION_ONLY` mode; zero Docker socket mounted; zero shell execution endpoints; `resolves_real_incident=False` always; bound SHA-256 `binding_hash` + TTL + separation of duties on approvals.
- **Observability Loopback Binding:** Prometheus (`127.0.0.1:9090`), Grafana (`127.0.0.1:3000`), Loki (`127.0.0.1:3100`), Alloy (`127.0.0.1:12345`), and Tempo (`127.0.0.1:3200`) are strictly loopback-bound. `notification-service:8085`, Actuator `:9091`, and `otel-collector:4317/4318` are internal-only.

## 2. Verified Security Issues & Gaps ⚠️

| Severity | Finding | Evidence | Recommended Fix |
| :-: | :--- | :--- | :--- |
| **HIGH** | **Host ports bound to `0.0.0.0` / `[::]`** (especially `mysql-db:3307` and internal-behind-gateway services `8081–8084`, `8086`) | `docker ps` output + `docker-compose.cinebook.override.yml:13` | Remap host bindings to `127.0.0.1:<port>:<port>` in override |
| **HIGH** | **No interactive login / user accounts / logout** | No `backend/app/api/routes/auth.py` | Implement password hashing (`argon2`/`bcrypt`), login, logout, expiry handling |
| **MEDIUM** | **JWT stored in `localStorage`** | `frontend/src/services/api.js` (`TOKEN_KEY`) | Move to `HttpOnly; SameSite=Strict` cookie or in-memory short-TTL token |
| **MEDIUM** | **No FastAPI rate limiting** | No rate-limit middleware in `backend/app/` | Add per-IP/per-user rate limiting (especially on login & evaluate endpoints) |
| **LOW** | **`audit_events.outcome` width is `varchar(16)`** | Live `SHOW COLUMNS` check | Non-destructive `ALTER` to `varchar(48)` once approved |
| **LOW** | **No dependency scanning (`pip-audit`/`npm audit`) or backup/restore test** | Not configured | Run during Phase 12F hardening |
