# AURA-Ops Synthetic Business Data Architecture (Phase 12C-07)

## Isolation Design (Resource-Conscious Localhost-Only)
- **Host Resources Observed:** `16,068.7 MB` total RAM (`792.8 MB` free physical RAM during full 15-container stack execution), `72.1 GB` free disk.
- Because a second full 9-container CineBook JVM stack would exceed free RAM, isolation uses **dedicated disposable test schemas** on `127.0.0.1:3307`:
  - `aura_test_cinebook_auth`, `aura_test_cinebook_catalog`, `aura_test_cinebook_booking`, `aura_test_cinebook_payment`, `aura_test_cinebook_admin` (schema DDLs cloned via `CREATE TABLE ... LIKE`; zero `cinebook_*` data copied).
  - `aura_test_ro_views` (all 11 `SQL SECURITY DEFINER` views pointing exclusively to `aura_test_cinebook_*`).
  - `'aura_test_ro'@'%'` granted `SELECT ON aura_test_ro_views.*` only (credentials stored in gitignored `backend/.env.test`).
- **Existing Dev Isolation Verified:** `cinebook_booking.booking`, `cinebook_catalog.movie`, `cinebook_payment.payment_order`, and `cinebook_booking.review` remain at `0` rows; `aura_ops_ro` and `aura_ops_app` grants remain unchanged.

## Synthetic Dataset (`run_id=SYNTH-12C07`, `seed=42`)
- **Customers:** `10` (`@aura-test.invalid`, `+91-00000100xx`)
- **Theater Owners:** `2` (`1` active, `1` inactive for `INV-07`)
- **Theaters / Movies / Layouts / Seat Categories / Showtimes:** `3` / `5` / `5` / `10` / `10` (non-overlapping 4h slots across `Screen 1`/`Screen 2`, durations `"120 min"`, `"2h 15m"`, `"135"`, `"110 min"`, `"2h 05m"`)
- **Bookings / Seat Locks:** `20` (`17` `CONFIRMED` with matching `seat_lock`, `3` `CANCELLED` with `0` `seat_lock`)
- **Payment Orders (Test Stub):** `13` (`10` `PAID` with `pay_test_*`, `3` `REFUNDED` with `rfnd_test_*`; zero external Razorpay calls)
- **Reviews / Settlements / Commission Config:** `10` reviews (ratings `3..5`, 1 per booking), `2` settlements (`1000.00` each, `commission_pct=10.00`)
