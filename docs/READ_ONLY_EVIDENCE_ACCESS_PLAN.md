# AURA-Ops — Read-Only Business Evidence Access Plan (`READ_ONLY_EVIDENCE_ACCESS_PLAN.md`)

> **Status:** **PROPOSAL ONLY — NOT EXECUTED** (requires explicit developer approval before creating any SQL view or DB account).  
> **SQL Artifact:** [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql) (verified read-only against actual MySQL `information_schema.COLUMNS` on `2026-12-25`).  
> **Security Baseline:** Existing `aura_ops_app` has **ZERO** SQL privileges on `cinebook_*` business schemas. This proposal preserves that separation.
>
> **Actual Schema Corrections (`2026-12-25`):**
> - `cinebook_admin` uses table **`settlement`** (not `settlement_payment`).
> - `cinebook_booking.booking` has `show_date` and `show_time` — **no `cancelled_at` or `show_date_time` column** — so `INV-05` cannot compute the 2-hour cutoff from SQL alone and additionally requires `booking-service` cancellation event logs.
> - `cinebook_catalog.showtime` + `cinebook_catalog.movie.duration` **can** supply `INV-08` intervals completely via read-only view, and `cinebook_booking.review` **can** supply aggregate `INV-09` integrity checks without exposing `cust_id`, `cust_name`, or `review_text`.
> - `cinebook_payment.razorpay_config` and `cinebook_auth.otp_store` / `customer` / `admin` are explicitly excluded.

---

## 1. Guiding Security Principles

1. **Aggregate / Boolean First:** Prefer boolean consistency flags, counts, and anonymized hashes over raw customer or payment rows.
2. **Dedicated Least-Privilege Account:** If approved, create a separate `aura_ops_ro` MySQL user granted `SELECT` **only** on dedicated `aura_ops_ro_views.*` views — never direct `SELECT` on base `cinebook_*` tables, and never reusing `aura_ops_app`.
3. **Zero PII / Payment Secrets:** Exclude customer emails, names, phone numbers, passwords, password hashes, OTPs, JWTs, Razorpay secrets, and raw card/payment payloads.
4. **Bounded Read-Only Queries:** Strict `LIMIT` / time-window filters, indexed join keys, and query timeout.
5. **Instant Rollback:** `DROP USER 'aura_ops_ro'@'%';` and `DROP VIEW` on each view immediately restores zero access with zero impact on `MyCineBook`.

---

## 2. Per-Invariant View Proposal (`8` DB-Dependent Invariants)

| Invariant | Required Business Schema & Tables | Minimum Columns Needed | Proposed Read-Only View | Sensitive Fields Excluded | Output Schema (Example) | Query Cost / Index Note |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`INV-01`** | `cinebook_booking`: `booking`, `seat_lock` | `showtime_id`, `seat_no`, `status`, `updated_at` | `v_inv01_booking_seat_lock` | `cust_id`, `cust_email`, `cust_name`, `payment_reference` | `(showtime_id, seat_no, booking_status, lock_count, is_consistent)` | Indexed on `(showtime_id, seat_no)` |
| **`INV-02`** | `cinebook_booking`: `booking` | `booking_group`, `booking_ref`, `seat_no`, `showtime_id`, `status` | `v_inv02_booking_group_consistency` | `cust_id`, `cust_email`, `cust_name` | `(group_hash, distinct_statuses, ref_format_valid, row_count)` | Windowed by `created_at >= NOW() - 1 DAY` |
| **`INV-03`** | `cinebook_payment`: `payment_order`; `cinebook_booking`: `booking` | `status`, `razorpay_payment_id IS NOT NULL`, `booking_group`, `amount_paise` | `v_inv03_paid_order_match` | `razorpay_signature`, `cust_email`, raw gateway JSON | `(order_hash, has_payment_id, booking_exists, amount_matches)` | Join on `booking_group` index |
| **`INV-04`** | `cinebook_payment`: `payment_order` | `status`, `refund_id IS NOT NULL`, `failure_reason`, `updated_at` | `v_inv04_refund_state_check` | `razorpay_signature`, customer PII | `(order_hash, payment_status, has_refund_id, updated_at)` | Flags known `BASELINE_KNOWN` rollback bug |
| **`INV-05`** | `cinebook_booking`: `booking` | `status`, `cancelled_at`, `show_date_time` | `v_inv05_cancellation_cutoff` | `cust_id`, `cust_email`, `cust_name` | `(booking_hash, minutes_before_showtime, is_compliant)` | Filter `status='CANCELLED'` + time window |
| **`INV-07`** | `cinebook_auth`: `theater_owner` | `owner_id`, `is_active` (correlated with auth log events) | `v_inv07_inactive_owner_ids` | `email`, `password_hash`, `phone`, `name`, tokens | `(owner_hash, is_active)` | Primary key lookup only |
| **`INV-10`** | `cinebook_admin`: `settlement_payment`, `commission_config` | `owner_id`, `amount_paid`, `commission_pct`, `paid_at` | `v_inv10_settlement_bounds` | Owner bank details, email, name | `(owner_hash, total_paid, computed_share, within_bounds)` | Aggregate `SUM()` per owner |
| **`INV-11`** | `cinebook_catalog`: `screen_layout`, `seat_category` | `theater_id`, `screen_name`, `total_seat_count`, `layout_json` | `v_inv11_screen_layout_integrity` | None (pure layout metadata) | `(theater_id, screen_name, declared_count, computed_count, categories_valid)` | Small config table scan |

---

## 3. Approval & Rollback Procedure

- **Approval Required:** Explicit developer sign-off before executing any `CREATE VIEW` or `CREATE USER 'aura_ops_ro'`.
- **Data Retention:** AURA-Ops stores only compact evaluation summaries (`invariant_evaluations`), never raw view rows.
- **Privacy:** All IDs exported from views use SHA-256 salted hashes (`*_hash`) — zero raw emails, names, phone numbers, or payment credentials cross the database boundary.
- **Rollback:**
  ```sql
  REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'aura_ops_ro'@'%';
  DROP USER IF EXISTS 'aura_ops_ro'@'%';
  -- Drop each v_inv* view created above
  ```
