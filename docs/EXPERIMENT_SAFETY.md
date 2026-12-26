# AURA-Ops — Experiment Safety Policy (`EXPERIMENT_SAFETY.md`)

> **Status:** Active Safety Policy (Phase 12D Executed Under Tier A Replay + Bounded Read-Only `F01`) | **Mandatory Mode:** **`SIMULATION_ONLY`** for all recovery actions.  
> **Rule:** Never run destructive fault injection, never mount the Docker socket into application code, never expose unrestricted fault-injection APIs, and never risk development volumes or real user/payment/email services.

## 0. Current Host Gate Check (`2026-12-26`)
- Measured host RAM: **`15.69 GB` total / `0.65 GB` free** (`< 2.0 GB` threshold → **Tier B isolated Docker Compose stack NOT started**).
- Minimal isolated Compose config [docker-compose.isolated-exp.yml](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/experiments/compose/docker-compose.isolated-exp.yml) validated (`EXP_COMPOSE_RC=0`, `mysql-exp:256m`, `catalog-service-exp:384m`, `api-gateway-exp:320m`, `127.0.0.1` ports `13307`/`18080`/`18082`, separate `aura_exp_net` & `aura_exp_db`).
- Pending `12C-06` RO DB SQL, `12C-01` password rotation, and loopback container recreation remain **unapproved and unexecuted**.

---

## 1. Non-Negotiable Safety Boundaries

1. **Development Data Protection:** Never run `docker compose down -v` on project `mycinebook`. Never alter or drop `mycinebook_db_data`, `prometheus_data`, `grafana_data`, `loki_data`, or `tempo_data`.
2. **External Side-Effect Ban:** Zero real emails (`MAIL_DEV_MODE` / SMTP disabled), zero real Razorpay calls/charges/refunds, zero Azure Blob writes during experiments.
3. **Host Resource Guardrails (15.69 GB RAM Laptop):**
   - **Pre-flight abort:** Refuse live container fault injection if `FreeRAM_GB < 2.0` (currently `0.49 GB` free → Tier A fixture/replay only).
   - **During-run abort:** Automatically abort any live pilot if host free RAM drops below `256 MB`, HTTP `5xx` error rate exceeds `20%`, Prometheus becomes unreachable, or duration exceeds `max_duration_sec` (`30s` default).
   - **Memory caps:** Any optional `aura-exp` isolated subset containers MUST set explicit `mem_limit` (`mysql-exp: 256m`, `catalog-exp: 384m`, `gateway-exp: 320m`).
4. **No Unrestricted Fault APIs:** No arbitrary shell execution, no dynamic container stop/kill HTTP endpoints, no arbitrary SQL endpoints, and no LLM-generated command execution.
5. **No Ground-Truth Leakage:** Prediction code receives **only** telemetry/fixture observations. Labels (`ground_truth_fault`, `ground_truth_service`) remain in a separate read-only store accessed only by post-hoc evaluation.
6. **Honest Evidence Classification:** Every run is tagged as one of `LIVE_ISOLATED`, `LIVE_DEVELOPMENT`, `FIXTURE_BASED`, `SIMULATED`, `BLOCKED`, or `UNSUPPORTED`. Classes are **never** pooled into misleading headline accuracy percentages.

---

## 2. Pre-Flight Checklist (Mandatory Before Any Live Pilot)

- [ ] Explicit written developer approval for Phase 12D and the specific scenario ID.
- [ ] Host `FreeRAM_GB >= 2.0` and `DiskC_Free_GB >= 10.0`.
- [ ] Snapshot current `docker ps` + `aura_ops` row counts (no mutations expected on dev stack).
- [ ] Confirm `aura_ops_app` has `0` grants on `cinebook_*`.
- [ ] Confirm separate Docker Compose project name (`-p aura-exp`) and isolated network (`aura_exp_net`).
- [ ] Confirm bounded timeout, request cap, and written rollback command.

---

## 3. Restoration & Post-Run Verification

After every scenario:
1. Remove any temporary fault condition (proxy delay / throttle / fixture state).
2. Confirm all `15/15` `mycinebook` + observability containers remain `Up` (`cinebook-mysql` `healthy`).
3. Confirm live `GET http://localhost:8080/api/catalog/theaters` returns `HTTP 200` and `INV-06` (`/api/bookings/internal/active-count`) returns `HTTP 404`.
4. Confirm `GET http://127.0.0.1:8000/health` returns `200` (`mysql`, `prometheus`, `loki`, `tempo` all `ok`).
5. Confirm `audit_events` SHA-256 hash chain passes `verify_chain()` with `intact=True`.
6. Record `cleanup_status` and `restoration_status` explicitly in exported JSON/CSV; mark `FAILED_RESTORATION` and **halt immediately** if any check fails.
