# AURA-Ops Phase 12C-06 Verification Report
**Phase:** Complete Behavioral Invariant-Based Observability & Live Business Evidence Integration
**Status:** Verified Complete (Local Dev Read-Only Views Active)

## Summary of Changes
1. **Approved Read-Only Views & Isolated Account (`observability/sql/ro_evidence_views_proposal.sql`):**
   - Created `aura_ops_ro_views` with all 11 `SQL SECURITY DEFINER` views on `127.0.0.1:3307`.
   - Provisioned `'aura_ops_ro'@'%'` with `SELECT ON aura_ops_ro_views.*` only (password stored locally in gitignored `backend/.env`, never printed or committed).
   - Verified MySQL error `1142` (`DENIED`) on direct access to `cinebook_auth.customer`, `cinebook_booking.booking`, `cinebook_payment.payment_order`, `aura_ops.users`, and `DELETE` for `aura_ops_ro`; verified `aura_ops_app` remains isolated from `cinebook_*`.
2. **Backend Adapter & Collectors:**
   - Added `AURA_RO_EVIDENCE_ENABLED`, `AURA_RO_DB_*`, `AURA_RO_QUERY_TIMEOUT_SECONDS` to `backend/app/core/config.py` and placeholders to `backend/.env.example`.
   - Created `backend/app/invariants/db_evidence_adapter.py` (`ALLOWED_RO_VIEWS` strict allowlist, bounded pool `pool_size=2`, `MAX_EXECUTION_TIME`, `LIMIT`, `parse_movie_duration_minutes`, secret redaction, graceful `INSUFFICIENT_EVIDENCE` fallback).
   - Wired `ReadOnlyEvidenceDbAdapter` into `BusinessEvidenceCollector`, `backend/app/api/deps.py`, `backend/app/main.py` (`InvariantScheduler`), and `backend/app/api/routes/invariants.py` (added `ro_evidence_enabled`, `live_conclusive_count`, `conclusive_coverage_pct` to `/summary`, and `invariant_code`/`source_type`/`severity` filters to `/evaluations`).
3. **Frontend Behavioral Dashboard (`frontend/src/pages/DiagnosisPages.jsx`, `App.jsx`, `services/api.js`):**
   - Upgraded `InvariantsPage` with 8 KPI cards, 4 Recharts visualizations (status pie, service coverage bar, evaluation duration bar, evidence source bar), multi-criteria filters, detail inspection panel, RBAC-gated `Run` / `Evaluate All`, and direct RCA navigation.
4. **Verification Results:**
   - Phase 12C-06 unit + live integration suite: **`8 passed, 0 failed, 0 skipped`**
   - Complete Python regression suite: **`97 passed, 0 failed, 0 skipped in 222.59s`**
   - Frontend Vitest: **`4 passed (4)`**; Vite build: **`2,874 modules`** (exit `0`)
   - Security hygiene: **`SECURITY_HYGIENE_OK`** (`292` files, `0` secret matches)
