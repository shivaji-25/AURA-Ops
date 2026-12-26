# AURA-Ops Behavioral Invariant Evidence Matrix (Phase 12C-06)

Generated from live `cinebook-mysql` (`127.0.0.1:3307`), `observability/sql/ro_evidence_views_proposal.sql`, and `backend/app/invariants/definitions.py`.

## Read-Only Database Isolation Summary
- **Dedicated account:** `'aura_ops_ro'@'%'`
- **Grants:** `USAGE ON *.*`, `SELECT ON aura_ops_ro_views.*` ONLY
- **Direct `cinebook_*` access:** Denied (MySQL error `1142`) for both `aura_ops_ro` and `aura_ops_app`
- **Excluded sensitive tables:** `cinebook_auth.customer`, `cinebook_auth.admin`, `cinebook_auth.otp_store`, `cinebook_payment.razorpay_config`

## Invariant-by-Invariant Matrix (`INV-01` – `INV-11`)

| ID | Service | Business Rule | Required Evidence | Live Source | View / Endpoint | Missing / Empty Condition | Live Dev DB State (`2026-12-26`) | Live Result |
|---|---|---|---|---|---|---|---|---|
| **INV-01** | `booking-service` | Confirmed booking has `BOOKED` seat lock & no orphan locks | `booking` + `seat_lock` | `RO_DB_VIEW` | `v_inv01_booking_seat_lock`, `v_inv01_orphan_seat_locks` | Empty tables (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-02** | `booking-service` | Booking group seats share status & valid `BK-*` ref | `booking` grouped by `booking_group_id` | `RO_DB_VIEW` | `v_inv02_booking_group_consistency` | Empty table (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-03** | `payment-service` | `PAID` order has `razorpay_payment_id`, valid `booking_group`, `amount > 0` | `payment_order` + `booking` | `RO_DB_VIEW` | `v_inv03_paid_order_match` | Empty table (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-04** | `payment-service` | Failed-after-capture orders reach `REFUNDED` with `refund_id` | `payment_order` | `RO_DB_VIEW` | `v_inv04_refund_state_check` | Empty table (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-05** | `booking-service` | Cancellation allowed only `>= 120` min before showtime | `booking` (`cancelled_at` missing in schema) | `RO_DB_VIEW` | `v_inv05_cancelled_showtimes` | Schema lacks `cancelled_at` & cancel log timestamp | `0` rows + missing column | `INSUFFICIENT_EVIDENCE` |
| **INV-06** | `api-gateway` | Internal `/api/bookings/internal/active-count` blocked publicly (`404`) | Gateway HTTP probe | `LIVE_API` | `GET /api/bookings/internal/active-count` | Gateway unreachable | HTTP `404` | `PASSED` |
| **INV-07** | `auth-service` | Inactive `theater_owner` (`is_active=0`) never receives JWT | `theater_owner` + auth JWT log | `RO_DB_VIEW` + Log | `v_inv07_inactive_owner_ids` | `0` inactive owners / no auth JWT log correlation | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-08** | `catalog-service` | Non-overlapping showtimes per `(theater, screen, date)` | `showtime` + `movie.duration` | `RO_DB_VIEW` / `LIVE_API` | `v_inv08_showtime_intervals`, `/api/catalog/movies/featured` | `0` showtimes or unparseable `duration` | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-09** | `booking-service` | Review ratings in `[1,5]` & `<= 1` review per booking | `review` aggregate | `RO_DB_VIEW` / `LIVE_API` | `v_inv09_review_integrity`, `/api/bookings/movies/{id}/reviews` | `total_reviews == 0` | `total_reviews = 0` | `INSUFFICIENT_EVIDENCE` |
| **INV-10** | `admin-service` | Settlement `total_paid <= owner_share` | `settlement` | `RO_DB_VIEW` | `v_inv10_settlement_totals` | Empty table (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
| **INV-11** | `catalog-service` | `screen_layout.total_seats` matches `row_config_json` & categories | `screen_layout` | `RO_DB_VIEW` | `v_inv11_screen_layout_integrity` | Empty table (`0` rows) | `0` rows | `INSUFFICIENT_EVIDENCE` |
