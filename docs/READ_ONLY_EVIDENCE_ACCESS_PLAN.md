# AURA-Ops — Read-Only Business Evidence Access Plan (`READ_ONLY_EVIDENCE_ACCESS_PLAN.md`)

> **Status:** **PROPOSAL ONLY — NOT EXECUTED** (`aura_ops_ro` count = `0`, `aura_ops_ro_views` count = `0`, confirmed `2026-12-26`).  
> **SQL Artifact:** [ro_evidence_views_proposal.sql](file:///c:/Users/shivaji/OneDrive/Desktop/AURA-Ops/observability/sql/ro_evidence_views_proposal.sql) (`TOTAL_MISSING_REFS = 0` against real MySQL `information_schema.COLUMNS`).  
> **Security Baseline:** `aura_ops_app` holds **ZERO** SQL grants on `cinebook_*` business schemas. This proposal preserves that strict separation via a dedicated `aura_ops_ro` account restricted to `SELECT ON aura_ops_ro_views.*`.

---

## 1. Real Schema Corrections Found During Validation (`2026-12-26`)

| Finding | Impact & Fix Applied in SQL Proposal |
| :--- | :--- |
| `cinebook_admin` table is `settlement` (not `settlement_payment`) | View `v_inv10_settlement_totals` queries `cinebook_admin.settlement` + scalar subquery for `commission_config` + `booking`/`theater` join for `gross_booking_sales` (avoids `CROSS JOIN` dropping rows when config empty). |
| `cinebook_booking.booking` lacks `cancelled_at` & `show_date_time` | **`INV-05` cannot compute the 2-hour cancellation cutoff from SQL alone.** View exports only `show_date`/`show_time` for correlation with `booking-service` cancellation event logs; without log timestamps, `INV-05` must remain `INSUFFICIENT_EVIDENCE`. |
| `cinebook_catalog.movie.duration` is `varchar(20)` | Changed `v_inv08_showtime_intervals` to return raw `duration_raw` so Python parses formats explicitly (no silent SQL coercion to `0` minutes). |
| `theater_owner.is_active` and `movie.is_active` are `bit(1)` | Cast `CAST(t.is_active AS UNSIGNED)` and filter `m.is_active = b'1'` for clean driver output. |
| Orphan `seat_lock` rows missed by `LEFT JOIN` | Added companion view `v_inv01_orphan_seat_locks` catching locks with zero matching `booking`. |
| `payment_order.booking_group` is nullable & unindexed | Documented in `INV-03`; 1-day `updated_at` window bounds table scan. |
| Sensitive tables excluded outright | `cinebook_payment.razorpay_config`, `cinebook_auth.otp_store`, `cinebook_auth.customer`, and `cinebook_auth.admin` are **never** referenced. |

---

## 2. Complete 11-Invariant Evidence Mapping (`INV-01` through `INV-11`)

| ID | Existing Evidence | Missing Evidence | Required Real DB Fields | Proposed Restricted View | Privacy Implications | Feasibility | Expected Validation Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **`INV-01`** | Declarative rule + fixtures | Live booking & lock rows | `booking(showtime_id, seat_no, status)`, `seat_lock(showtime_id, seat_no)` | `v_inv01_booking_seat_lock` + `v_inv01_orphan_seat_locks` | Excludes `cust_id`, `payment_reference`, PII | **High** (after approval) | `PASSED` or `FAILED` |
| **`INV-02`** | Declarative rule + fixtures | Live booking group rows | `booking(booking_group, cust_id, showtime_id, status, booking_ref, seat_no, created_at)` | `v_inv02_booking_group_consistency` | `SHA2` hashed group ID; `COUNT(DISTINCT cust_id)` only | **High** (after approval) | `PASSED` or `FAILED` |
| **`INV-03`** | Declarative rule + fixtures | Live payment & booking rows | `payment_order(payment_order_id, razorpay_payment_id, amount_paise, booking_group, status, updated_at)`, `booking(booking_group, amount)` | `v_inv03_paid_order_match` | `SHA2` order hash; boolean `has_payment_id`; excludes email/name/`razorpay_config` | **High** (after approval) | `PASSED` or `FAILED` (if `booking_group` non-null) |
| **`INV-04`** | Declarative rule + `BASELINE_KNOWN` | Live failed/refunded orders | `payment_order(payment_order_id, status, refund_id, failure_reason, updated_at)` | `v_inv04_refund_state_check` | `SHA2` hash; boolean flags only; excludes raw failure/PII text | **High** (after approval) | Flags `BASELINE_KNOWN` rollback bug if triggered |
| **`INV-05`** | Declarative rule + fixtures | **`cancelled_at` absent in DB** + cancellation logs | `booking(booking_id, status, show_date, show_time)` + **external `booking-service` log timestamp** | `v_inv05_cancelled_showtimes` *(partial)* | `SHA2` booking hash only; zero PII | **Partial / Log-Dependent** | **`INSUFFICIENT_EVIDENCE`** without cancellation logs |
| **`INV-06`** | **Live HTTP 404 via API Gateway** | None | None (no DB needed) | None | Zero PII | **Live Complete** | **`PASSED`** (verified live) |
| **`INV-07`** | Declarative rule + fixtures | Inactive owner IDs + auth logs | `theater_owner(owner_id, is_active)` | `v_inv07_inactive_owner_ids` | `SHA2` owner hash + `is_active` (`0`/`1`); zero email/hash/phone/OTP | **High** (correlated w/ auth logs) | `PASSED` / `INSUFFICIENT_EVIDENCE` (no failed auth events) |
| **`INV-08`** | Partial public catalog API (lacks `endDateTime`) | Raw `movie.duration` + all active showtimes | `showtime(movie_id, screen, show_date, show_time)`, `movie(movie_id, theater_id, duration, is_active)` | `v_inv08_showtime_intervals` | Zero PII (public catalog metadata) | **High** (Python duration parser) | `PASSED` / `FAILED` / `INSUFFICIENT_EVIDENCE` (unparseable duration) |
| **`INV-09`** | Partial public reviews API (`0` reviews) | Aggregate review counts | `review(rating, booking_id)` | `v_inv09_review_integrity` | Pure aggregate counts; excludes `cust_id`, `cust_name`, `review_text` | **High** | `PASSED` or `INSUFFICIENT_EVIDENCE` (if 0 reviews) |
| **`INV-10`** | Declarative rule + `BASELINE_KNOWN` | Settlement totals & gross sales | `settlement(owner_id, status, amount)`, `commission_config(commission_pct)`, `theater(theater_id, owner_id)`, `booking(theater_id, status, amount)` | `v_inv10_settlement_totals` | `SHA2` owner hash; numeric sums only; excludes `notes` & PII | **High** (after approval) | Flags overpayment / `BASELINE_KNOWN` |
| **`INV-11`** | Declarative rule + fixtures | Screen layout & seat categories | `screen_layout(theater_id, screen_name, row_count, total_seat_count, layout_json)`, `seat_category(theater_id, screen_name, category)` | `v_inv11_screen_layout_integrity` | Zero PII (pure theater config) | **High** (after approval) | `PASSED` or `FAILED` |

---

## 3. Approval & Instant Rollback Procedure

- **Explicit Approval Required:** Zero `CREATE DATABASE`, `CREATE VIEW`, `CREATE USER`, or `GRANT` statements executed.
- **Account Isolation:** Dedicated `aura_ops_ro` user receives `SELECT ON aura_ops_ro_views.*` only (generated 32-char CSPRNG password saved locally in `.env` — never in Git or chat). `aura_ops_app` remains at **zero `cinebook_*` grants**.
- **Instant Rollback:**
  ```sql
  REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'aura_ops_ro'@'%';
  DROP USER IF EXISTS 'aura_ops_ro'@'%';
  DROP DATABASE IF EXISTS aura_ops_ro_views;
  ```
