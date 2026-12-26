# AURA-Ops Database Security Report

| Account | Host | Authorized Access | Unauthorized Access Verified Denied (`1142`) | Remaining Risk |
|---|---|---|---|---|
| `aura_ops_app` | `%` | `SELECT, INSERT, UPDATE, DELETE` on 16 `aura_ops` tables; `SELECT, INSERT` on `audit_events`; `SELECT` on `alembic_version` | `cinebook_auth.customer`, `cinebook_*` business schemas, `UPDATE/DELETE` on `audit_events` | Wildcard `%` host binding (local Docker bridge dev only; loopback override prepared) |
| `aura_ops_ro` | `%` | `SELECT ON aura_ops_ro_views.*` only (11 `SQL SECURITY DEFINER` views) | `cinebook_auth.customer`, `cinebook_booking.booking`, `cinebook_payment.payment_order`, `aura_ops.users`, `DELETE` | Wildcard `%` host binding; `INV-05` lacks `cancelled_at` |
| `aura_test_ro` | `%` | `SELECT ON aura_test_ro_views.*` only (isolated synthetic test views) | All `cinebook_*` and `aura_ops` tables | Local test-only account |
