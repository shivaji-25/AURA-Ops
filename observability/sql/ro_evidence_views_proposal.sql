-- =============================================================================
-- AURA-Ops — Phase 12C-06 Read-Only Business Evidence Views PROPOSAL
-- STATUS: NOT EXECUTED — REQUIRES EXPLICIT DEVELOPER APPROVAL BEFORE RUNNING!
-- =============================================================================
-- Verified read-only against actual MySQL information_schema.COLUMNS on
-- 2026-12-25. Excludes ALL passwords, password_hash, OTPs, emails, phone
-- numbers, customer names, review_text, and razorpay_config / signatures.
-- Preserves ZERO cinebook_* grants on aura_ops_app.
--
-- IMPORTANT FINDING FROM ACTUAL SCHEMA INSPECTION:
--   * cinebook_admin table is `settlement` (NOT `settlement_payment`).
--   * cinebook_booking.booking has `show_date` and `show_time` (NO `cancelled_at`
--     or `show_date_time` column!) -> INV-05 CANNOT compute cancellation cutoff
--     from SQL alone; requires booking-service cancellation event logs.
--   * cinebook_catalog.showtime + cinebook_catalog.movie.duration CAN check
--     INV-08 completely via read-only view.
--   * cinebook_booking.review CAN check INV-09 completely via aggregate view.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS aura_ops_ro_views
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- INV-01: Seat lock uniqueness & confirmed booking consistency (NO PII/payment_ref)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv01_booking_seat_lock AS
SELECT
    b.showtime_id,
    b.seat_no,
    b.status AS booking_status,
    COALESCE(sl.lock_count, 0) AS lock_count,
    CASE
        WHEN b.status <> 'CANCELLED' AND COALESCE(sl.lock_count, 0) = 1 THEN 1
        WHEN b.status = 'CANCELLED' AND COALESCE(sl.lock_count, 0) = 0 THEN 1
        ELSE 0
    END AS is_consistent
FROM cinebook_booking.booking b
LEFT JOIN (
    SELECT showtime_id, seat_no, COUNT(*) AS lock_count
    FROM cinebook_booking.seat_lock
    GROUP BY showtime_id, seat_no
) sl ON sl.showtime_id = b.showtime_id AND sl.seat_no = b.seat_no;

-- INV-01b: Orphan seat locks with zero matching booking row
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv01_orphan_seat_locks AS
SELECT
    sl.showtime_id,
    sl.seat_no,
    1 AS is_orphan_lock
FROM cinebook_booking.seat_lock sl
LEFT JOIN cinebook_booking.booking b
  ON b.showtime_id = sl.showtime_id AND b.seat_no = sl.seat_no
WHERE b.booking_id IS NULL;

-- INV-02: Booking group consistency & booking_ref format (hashed group key, NO PII)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv02_booking_group_consistency AS
SELECT
    SHA2(CONCAT(b.booking_group, ':aura-inv02'), 256) AS group_hash,
    COUNT(*) AS row_count,
    COUNT(DISTINCT b.cust_id) AS distinct_customers,
    COUNT(DISTINCT b.showtime_id) AS distinct_showtimes,
    COUNT(DISTINCT b.status) AS distinct_statuses,
    MIN(CASE WHEN b.booking_ref = CONCAT(b.booking_group, '_', b.seat_no) THEN 1 ELSE 0 END) AS ref_format_valid
FROM cinebook_booking.booking b
WHERE b.created_at >= NOW() - INTERVAL 1 DAY
GROUP BY b.booking_group;

-- INV-03: PAID payment_order matches booking_group & amount (NO email/name/signature/razorpay_config)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv03_paid_order_match AS
SELECT
    SHA2(CONCAT(p.payment_order_id, ':aura-inv03'), 256) AS order_hash,
    CASE WHEN p.razorpay_payment_id IS NOT NULL AND p.razorpay_payment_id <> '' THEN 1 ELSE 0 END AS has_payment_id,
    COALESCE(bg.row_count, 0) AS booking_row_count,
    CASE WHEN COALESCE(bg.row_count, 0) > 0 THEN 1 ELSE 0 END AS booking_group_exists,
    p.amount_paise,
    CAST(ROUND(COALESCE(bg.total_amount, 0) * 100) AS SIGNED) AS booking_total_paise,
    p.updated_at
FROM cinebook_payment.payment_order p
LEFT JOIN (
    SELECT booking_group, COUNT(*) AS row_count, SUM(amount) AS total_amount
    FROM cinebook_booking.booking
    GROUP BY booking_group
) bg ON bg.booking_group = p.booking_group
WHERE p.status = 'PAID'
  AND p.updated_at >= NOW() - INTERVAL 1 DAY;

-- INV-04: Failed confirm-paid must reach REFUNDED with non-null refund_id (NO PII/secrets)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv04_refund_state_check AS
SELECT
    SHA2(CONCAT(p.payment_order_id, ':aura-inv04'), 256) AS order_hash,
    p.status AS payment_status,
    CASE WHEN p.refund_id IS NOT NULL AND p.refund_id <> '' THEN 1 ELSE 0 END AS has_refund_id,
    CASE WHEN p.failure_reason IS NOT NULL AND p.failure_reason <> '' THEN 1 ELSE 0 END AS has_failure_reason,
    p.updated_at
FROM cinebook_payment.payment_order p
WHERE (p.status IN ('FAILED', 'REFUNDED') OR p.failure_reason IS NOT NULL)
  AND p.updated_at >= NOW() - INTERVAL 7 DAY;

-- INV-05: PARTIAL ONLY — `booking` table lacks `cancelled_at`! Must correlate with booking-service logs.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv05_cancelled_showtimes AS
SELECT
    SHA2(CONCAT(b.booking_id, ':aura-inv05'), 256) AS booking_hash,
    b.status,
    b.show_date,
    b.show_time
FROM cinebook_booking.booking b
WHERE b.status = 'CANCELLED';

-- INV-07: Inactive theater owners (hashed ID only; cast BIT(1) to unsigned; ZERO PII/auth secrets)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv07_inactive_owner_ids AS
SELECT
    SHA2(CONCAT(t.owner_id, ':aura-inv07'), 256) AS owner_hash,
    CAST(t.is_active AS UNSIGNED) AS is_active
FROM cinebook_auth.theater_owner t;

-- INV-08: Showtime interval source (`movie.duration` is VARCHAR(20) — parse safely in Python, never coerce!)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv08_showtime_intervals AS
SELECT
    m.theater_id,
    s.screen,
    s.show_date,
    s.show_time,
    m.duration AS duration_raw,
    TIMESTAMP(s.show_date, s.show_time) AS start_dt
FROM cinebook_catalog.showtime s
JOIN cinebook_catalog.movie m ON m.movie_id = s.movie_id
WHERE m.is_active = b'1';

-- INV-09: Review uniqueness & rating bounds (NO cust_id, cust_name, or review_text!)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv09_review_integrity AS
SELECT
    COUNT(*) AS total_reviews,
    SUM(CASE WHEN rating < 1 OR rating > 5 OR rating IS NULL THEN 1 ELSE 0 END) AS out_of_bound_ratings,
    (SELECT COUNT(*) FROM (
        SELECT booking_id FROM cinebook_booking.review GROUP BY booking_id HAVING COUNT(*) > 1
    ) dup) AS duplicate_booking_reviews
FROM cinebook_booking.review;

-- INV-10: Settlement totals vs computed owner share (table is `settlement`; NO notes/owner PII)
-- Uses scalar subquery so empty `commission_config` never drops settlement rows.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv10_settlement_totals AS
SELECT
    SHA2(CONCAT(s.owner_id, ':aura-inv10'), 256) AS owner_hash,
    SUM(CASE WHEN s.status = 'PAID' THEN s.amount ELSE 0 END) AS total_paid,
    COUNT(*) AS settlement_count,
    (SELECT MAX(commission_pct) FROM cinebook_admin.commission_config) AS commission_pct,
    COALESCE((
        SELECT SUM(b.amount)
        FROM cinebook_booking.booking b
        JOIN cinebook_catalog.theater t ON t.theater_id = b.theater_id
        WHERE t.owner_id = s.owner_id AND b.status IN ('CONFIRMED', 'WATCHED')
    ), 0) AS gross_booking_sales
FROM cinebook_admin.settlement s
GROUP BY s.owner_id;

-- INV-11: Screen layout metadata vs declared seat count & seat categories (pure config, zero PII)
CREATE OR REPLACE SQL SECURITY DEFINER VIEW aura_ops_ro_views.v_inv11_screen_layout_integrity AS
SELECT
    sl.theater_id,
    sl.screen_name,
    sl.row_count,
    sl.total_seat_count,
    sl.layout_json,
    (SELECT GROUP_CONCAT(DISTINCT sc.category ORDER BY sc.category SEPARATOR ',')
     FROM cinebook_catalog.seat_category sc
     WHERE sc.theater_id = sl.theater_id AND sc.screen_name = sl.screen_name) AS defined_categories
FROM cinebook_catalog.screen_layout sl;

-- Separate dedicated read-only evidence account (replace placeholder securely at approval time!)
-- CREATE USER 'aura_ops_ro'@'%' IDENTIFIED BY '<SET_STRONG_RANDOM_32_CHAR_SECRET>';
-- GRANT SELECT ON aura_ops_ro_views.* TO 'aura_ops_ro'@'%';
-- FLUSH PRIVILEGES;

-- Instant rollback procedure:
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'aura_ops_ro'@'%';
-- DROP USER IF EXISTS 'aura_ops_ro'@'%';
-- DROP DATABASE IF EXISTS aura_ops_ro_views;
