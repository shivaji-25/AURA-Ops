# MyCineBook — Existing System Analysis (Architecture, Invariants, Probes & Gaps)

> **Purpose:** Deep architectural, security, observability, and AIOps-readiness analysis of `MyCineBook/` based strictly on verified source inspection. Every finding cites its file path; unverified runtime behaviors are explicitly labeled.

---

## 1. Architecture & Service Dependency Diagram (Mermaid)

```mermaid
flowchart LR
    User["Browser / User"]
    FE["cinebook-frontend<br/>React 19 / Vite<br/>(:80 / :5173)"]
    GW["api-gateway<br/>Spring Cloud Gateway<br/>(:8080)"]

    AUTH["auth-service (:8081)"]
    CAT["catalog-service (:8082)"]
    BOOK["booking-service (:8083)"]
    PAY["payment-service (:8084)"]
    NOTIF["notification-service (:8085)<br/>(Internal Only)"]
    ADMIN["admin-service (:8086)"]

    MYSQL[("MySQL 8.0 (:3306)<br/>5 Logical Schemas")]
    SMTP["Gmail SMTP<br/>(smtp.gmail.com:587)"]
    RZP["Razorpay API<br/>(api.razorpay.com/v1)"]
    AZ["Azure Blob Storage<br/>(movie-posters)"]

    User --> FE
    FE -->|"HTTP/JSON + Bearer JWT<br/>(/api/*)"| GW

    GW -->|"/api/auth/**"| AUTH
    GW -->|"/api/catalog/**"| CAT
    GW -->|"/api/bookings/**<br/>(blocks /internal/)"| BOOK
    GW -->|"/api/payments/**"| PAY
    GW -->|"/api/admin/**"| ADMIN

    CAT -->|"GET /api/bookings/internal/active-count<br/>(X-Internal-Api-Key)"| BOOK
    CAT -->|"GET /api/bookings/movies/{id}/reviews<br/>(No Auth)"| BOOK

    BOOK -->|"GET /api/catalog/showtimes/{id}<br/>(No Auth)"| CAT
    BOOK -->|"POST /api/notifications/booking-confirmation<br/>(No header sent! See §4)"| NOTIF

    PAY -->|"POST /api/bookings/internal/quote<br/>(X-Internal-Api-Key)"| BOOK
    PAY -->|"POST /api/bookings/internal/confirm-paid<br/>(X-Internal-Api-Key)"| BOOK

    ADMIN -->|"GET /api/auth/admin/{stats,owners/*}<br/>(Fwd Admin JWT)"| AUTH
    ADMIN -->|"GET /api/catalog/admin/{stats,theaters}<br/>(Fwd Admin JWT)"| CAT
    ADMIN -->|"GET /api/bookings/admin/{stats,recent,earnings-by-theater}<br/>(Fwd Admin JWT)"| BOOK

    AUTH --> MYSQL
    CAT --> MYSQL
    BOOK --> MYSQL
    PAY --> MYSQL
    ADMIN --> MYSQL

    AUTH -->|"STARTTLS OTP / Approval"| SMTP
    NOTIF -->|"STARTTLS Confirmation"| SMTP
    PAY -->|"Basic Auth (Orders/Refunds)"| RZP
    CAT -->|"Blob Upload"| AZ
```

> **Note:** Notice the **bidirectional dependency** between `catalog-service` and `booking-service`, and the **missing `X-Internal-Api-Key` header** in `booking-service/NotificationClient.java` (detailed in Section 4.2)!

---

## 2. Service-to-Service Communication Matrix

All inter-service calls are **synchronous HTTP/JSON** via Spring `RestClient` (no message broker, queue, gRPC, or service discovery). **Zero** `RestClient` beans configure connect timeout, read timeout, retry, or circuit breakers. Only `api-gateway` sets HTTP timeouts (`connect-timeout: 5000ms`, `response-timeout: 15s`, `api-gateway/src/main/resources/application.yml:56-58`).

| Caller | Target | Method & Path | Auth Mechanism | Timeout | Error Handling | Evidence |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| `catalog-service` | `booking-service` | `GET /api/bookings/internal/active-count?theaterId=&screen=` | `X-Internal-Api-Key` | **None** | Soft-fail → returns `0` (`log.warn`) | `catalog-service/.../service/BookingServiceClient.java:31-47` |
| `catalog-service` | `booking-service` | `GET /api/bookings/movies/{movieId}/reviews` | None (`permitAll`) | **None** | Soft-fail → `Rating(null, 0L)` (`log.warn`) | `catalog-service/.../service/RatingClient.java:31-43` |
| `booking-service` | `catalog-service` | `GET /api/catalog/showtimes/{showtimeId}` | None (`permitAll`) | **None** | Throws `404` or `503` (no log) | `booking-service/.../service/CatalogServiceClient.java:21-36` |
| `booking-service` | `notification-service` | `POST /api/notifications/booking-confirmation` | **None sent** (bug: target requires `X-Internal-Api-Key`!) | **None** | Soft-fail (`log.warn`) | `booking-service/.../service/NotificationClient.java:27-48` |
| `payment-service` | `booking-service` | `POST /api/bookings/internal/quote` | `X-Internal-Api-Key` | **None** | Throws `502` or `503` (no log) | `payment-service/.../service/BookingServiceClient.java:26-43` |
| `payment-service` | `booking-service` | `POST /api/bookings/internal/confirm-paid` | `X-Internal-Api-Key` | **None** | `409` → `SEAT_CONFLICT`; null → `502`; else triggers auto-refund | `payment-service/.../service/BookingServiceClient.java:48-67` |
| `admin-service` | `auth-service` | `GET /api/auth/admin/{stats,owners/pending,owners/active}` | Forwards `Authorization` header | **None** | Throws `502` or `503` (no log) | `admin-service/.../service/SiblingServiceClient.java:33-61` |
| `admin-service` | `catalog-service` | `GET /api/catalog/admin/{stats,theaters}` | Forwards `Authorization` header | **None** | Throws `502` or `503` (no log) | `admin-service/.../service/SiblingServiceClient.java:63-69` |
| `admin-service` | `booking-service` | `GET /api/bookings/admin/{stats,recent,earnings-by-theater}` | Forwards `Authorization` header | **None** | Throws `502` or `503` (no log) | `admin-service/.../service/SiblingServiceClient.java:71-84` |
| `payment-service` | Razorpay | `POST /v1/orders`, `POST /v1/payments/{id}/refund` | Basic Auth (`keyId:keySecret`) | **None** | `502` on create; `null` + `log.error` on refund | `payment-service/.../service/RazorpayClient.java:33-76` |

---

## 3. Authentication, Authorization & Cryptographic Mechanisms

- **JWT (HS256, `jjwt:0.12.6`):** Issued by `auth-service` (`auth-service/.../security/JwtUtil.java:21-111`) with claims `iss` (`cinebook-auth-service`), `sub` (`userId`), `email`, `name`, `role` (`CUSTOMER` / `OWNER` / `ADMIN`), `type` (`access` / `refresh`), `iat`, `exp`. All services require `JWT_SECRET` ≥ 32 UTF-8 bytes.
  - **Gap:** None of the 6 verifying services (`api-gateway`, `auth`, `catalog`, `booking`, `payment`, `admin`) validate the `iss` claim in `parseClaims()`.
  - **Password reset JWT:** 15-min TTL, `sub=email`, `type="password_reset"`, **no `role` claim** (cross-role reset risk), stateless (reusable until expiry).
  - **Refresh flow:** `POST /api/auth/refresh` returns a new `accessToken` only; no rotation, no DB active-user re-check.
- **Gateway Edge Filtering:**
  - `InternalPathBlockFilter` (order `-200`): blocks paths containing `"/internal/"` with `404` (`api-gateway/.../filter/InternalPathBlockFilter.java:18-35`).
  - `JwtValidationFilter` (order `-100`): rejects invalid `Bearer` tokens (`401`), passes requests without `Bearer` prefix through to backends (`api-gateway/.../filter/JwtValidationFilter.java:47-64`).
- **Machine-to-Machine (`X-Internal-Api-Key`):** Checked by `InternalApiKeyFilter` in `booking-service` (`ROLE_INTERNAL_SERVICE`) and `notification-service` (servlet filter on `/api/notifications/*`). Both use non-constant-time `.equals()`.
- **Password Hashing:** `BCryptPasswordEncoder(12)` (`auth-service/.../config/SecurityConfig.java:32-37`).
- **Rate Limiting:** In-memory `ConcurrentHashMap<String, List<Instant>>` sliding window (`auth-service/.../util/RateLimiter.java:17-42`). Applied to customer register/login (`10/5m`), owner login (`10/5m`), admin login (`5/10m`). Uses `getRemoteAddr()` (collapses behind gateway/proxy); never evicts stale keys.
- **Secret Encryption at Rest:** `payment-service` stores Razorpay `key_secret` encrypted with **AES-256-GCM** (random 12-byte IV, 128-bit tag, 32-byte Base64 `ENCRYPTION_MASTER_KEY`) in `payment-service/.../util/CryptoUtil.java:13-62`.
- **Webhook/Payment Integrity:** Constant-time `MessageDigest.isEqual` over lowercase hex `HmacSHA256(orderId + "|" + paymentId, keySecret)` (`payment-service/.../service/PaymentService.java:144-156`).
- **CORS State:** Active at `api-gateway` (`globalcors`, `DeduplicateResponseHeader` commented out). In **all 5** resource services (`auth`, `catalog`, `booking`, `payment`, `admin`), `config/CorsConfig.java` is completely commented out while `SecurityConfig` still injects `CorsConfigurationSource` (in Spring Framework 6, `mvcHandlerMappingIntrospector` implements `CorsConfigurationSource`; **actual startup behavior is unverified until run**).

---

## 4. Verified Code Defects & Risks (Baseline — Before Fault Injection)

Important for AURA-Ops evaluation so baseline bugs are **not** mistaken for injected faults:

### 4.1 High / Critical Defects

1. **`@Transactional` rollback loses payment failure/refund state** (`payment-service/.../service/PaymentService.java:79-140`): `verifyAndBook()` saves `FAILED` or `REFUNDED` status and then throws unchecked `ApiException`, causing Spring to roll back the DB transaction to `CREATED` — enabling signature replay and losing `refundId`/`failureReason`. Also sets `status = REFUNDED` even when `refundId == null`.
2. **Broken `catalog-service` → `booking-service` active-booking contract** (`catalog-service/.../service/BookingServiceClient.java:33-42` vs `booking-service/.../controller/InternalBookingController.java:23-27`): Caller reads `response.get("count")` from a raw `Map`, while callee returns `ApiResponse<{count: N}>` (`{"data":{"count":N}}`). `countActiveBookings()` **always returns `0`**, silently disabling screen-layout conflict protection.
3. **Missing `X-Internal-Api-Key` header in `booking-service` → `notification-service`** (`booking-service/.../service/NotificationClient.java:27-48` vs `notification-service/.../config/InternalApiKeyFilter.java:36-41`): `NotificationClient` sends no `X-Internal-Api-Key` header, so booking confirmation emails will be rejected with `401` (swallowed as a `WARN` log).
4. **Outbound HTTP calls held inside `@Transactional`** (`PaymentService.java:79-140`, `BookingService.java:93-143`): With zero `RestClient` timeouts, slow downstream services can exhaust HikariCP pools and hold InnoDB seat locks indefinitely.
5. **Password hash leak** (`auth-service/.../controller/AdminAuthController.java:54-57` & `entity/TheaterOwner.java:24-25`): `GET /api/auth/admin/owners/pending` returns raw `TheaterOwner` entities without `@JsonIgnore` on `passwordHash`.
6. **Missing Nginx SPA fallback** (`cinebook-frontend/Dockerfile:21-25`): Refreshing/deep-linking any non-`/` route in Docker returns Nginx `404`.
7. **Concurrent double-verify race** (`PaymentService.java:81-101`): No pessimistic lock or `@Version` on `PaymentOrder`; concurrent `/verify` calls can both pass the `CREATED` check.
8. **Retroactive commission recalculation & unguarded `markPaid`** (`admin-service/.../service/SettlementService.java:36,59-62,85-100`): Changing `commissionPct` retroactively alters historical payouts; `markPaid` has no idempotency key, no `ownerId` existence check, and allows arbitrary overpayment.
9. **Active Actuator endpoints missing across all 7 Java services**: `/actuator/health` is configured or permitted in every service, but `spring-boot-starter-actuator` is missing from every `pom.xml`.

### 4.2 Notable Medium / Low Defects

- **`NotificationController` returns HTTP `200` on delivery failure** (`{ success: false }`, `NotificationController.java:24-25`).
- **Uncaught Spring `MailException`** in both `EmailService` classes (only `MessagingException | UnsupportedEncodingException` caught).
- **HTML injection** in both `EmailService` templates (`.formatted(...)` without escaping).
- **N+1 HTTP & DB queries** in `catalog-service/.../service/MovieService.java:81-102` (1 DB query + 1 HTTP call to `booking-service` per movie in search/featured lists).
- **Seat validation gaps** (`booking-service/.../service/SeatPricingService.java:20-35`, `BookingService.java:56-143`): only checks 1st char of seat code, never validates `movieId` matches `showtimeId`, falls back to `DEFAULT_PRICE=150` for invalid seats.
- **Review allowed before showtime** (`booking-service/.../service/ReviewService.java:35-37`): permits `CONFIRMED` bookings even before showtime.
- **Frontend auth desync on refresh failure** (`cinebook-frontend/src/api/client.js:66-70` vs `AuthContext.jsx:13-15,55`): clears tokens but leaves `cinebook_user` in state/storage.
- **No `confirmPassword` check** on owner registration (`auth-service/.../service/OwnerAuthService.java:38-52`).
- **No idempotency on `confirmPaidBooking`** (`booking-service/.../entity/Booking.java:77-78` lacks unique constraint on `payment_reference`).
- **`@Index` column name mismatch** in `payment-service/.../entity/PaymentOrder.java:7-10` (`custId`/`razorpayOrderId` vs `cust_id`/`razorpay_order_id`).
- **Filter order bug** in `booking-service/.../config/SecurityConfig.java:48-49`: `jwtAuthFilter` runs after `internalApiKeyFilter` and can clear `SecurityContext` if a Bearer header is also present on `/internal/**`.
- **Midnight-spanning showtime overlap gap** (`catalog-service/.../service/ShowtimeService.java:127-139`).
- **`Map.of(...)` NPE risks** on nullable `custEmail` (`payment-service/BookingServiceClient.java:54-56`) and nullable `custName` (`booking-service/NotificationClient.java:31-41`).
- **Timezone mismatch:** JDBC URL forces `serverTimezone=UTC`, while Java code compares `LocalDateTime.now()` in JVM local time.
- **Hardcoded Azure frontend URL** in `auth-service/.../service/OwnerAuthService.java:28` (and missing `/owner/login` path).
- **Zero automated tests** (`*Test*.java` count = `0` in `MyCineBook/`).

---

## 5. Logging, Metrics & Distributed Tracing (Observability Gaps)

| Pillar | Current State in `MyCineBook/` | Exact Evidence |
| :--- | :--- | :--- |
| **Logs** | Plain SLF4J text logs to stdout only; **no JSON formatting**, **no `MDC`**, **no correlation/trace IDs**. Only **9 `Logger` call sites** exist across all 7 backend services (`admin-service` and `api-gateway` have **0**; `GlobalExceptionHandler` swallows all unexpected exceptions with **0** logs in every service). | `DataSeeder.java`, `EmailService.java` (auth & notif), `BookingServiceClient.java` (catalog), `PosterUploadService.java`, `RatingClient.java`, `BookingService.java`, `NotificationClient.java`, `PaymentService.java`, `RazorpayClient.java` |
| **Metrics** | **0** — No `spring-boot-starter-actuator`, no `micrometer-registry-prometheus`, no `/actuator/prometheus`, no custom counters/timers (e.g., seat conflicts, payment refunds, OTP failures). | All 7 `pom.xml` files |
| **Distributed Tracing** | **0** — No OpenTelemetry agent/SDK, no Micrometer Tracing, no `traceparent` / `X-Request-Id` propagation across `api-gateway` or any `RestClient`. | All 7 `pom.xml` files & `RestClientConfig.java` files |
| **Container Healthchecks** | Only `mysql-db` has a healthcheck; 0/7 Java services and frontend have healthchecks. | `MyCineBook/docker-compose.yml` |
| **Alerting / Dashboards** | None inside `MyCineBook/`. (A starter skeleton exists in `AURA-Ops/observability/` — see `docs/PROJECT_STATUS.md`.) | `MyCineBook/` inspection |

---

## 6. Main Business Workflows

1. **Customer Registration & Login:** `Register` → `POST /api/auth/customer/register` (OTP stored + emailed or returned as `devOtp`) → `verify-otp` (`Customer` created, JWT pair issued) → `login` / `refresh`.
2. **Owner Onboarding & Approval:** Owner registers + verifies OTP (`isActive=false`) → Admin calls `GET /api/auth/admin/owners/pending` → `POST /api/auth/admin/owners/{id}/approve` (`isActive=true`, email sent) → Owner logs in.
3. **Catalog & Showtime Management (Owner):** Create theater → configure screen layout & seat categories (`PUT /screen-layout` checks `booking-service` active count) → add movie → upload poster (Azure Blob) → schedule showtime (overlap check).
4. **Discovery & Browsing (Customer):** `GET /api/catalog/movies/featured` or `/movies?q=` (hydrates rating per movie from `booking-service`) → `/movies/{id}` → `/showtimes/{id}` + `GET /api/bookings/booked-seats?showtimeId=`.
5. **Paid Seat Booking (Critical Transaction Path):**
   `SeatPicker` → debounced `POST /api/bookings/quote` → `POST /api/payments/razorpay/create-order` (server calls `POST /api/bookings/internal/quote`, then Razorpay `POST /v1/orders`) → Razorpay Checkout modal → `POST /api/payments/razorpay/verify` (HMAC check → `POST /api/bookings/internal/confirm-paid` → saves `booking` + `seat_lock` → async/best-effort `POST /api/notifications/booking-confirmation`; auto-refunds on booking failure).
6. **Cancellation & Review:** `POST /api/bookings/{id}/cancel` (`≥ 2h` before showtime, marks `CANCELLED`, deletes `seat_lock`) → `POST /api/bookings/{id}/reviews` (1 per booking).
7. **Admin Platform Dashboard & Settlements:** `GET /api/admin/dashboard` (5 sequential calls) → `GET /api/admin/settlements` (3 sequential calls + local `SUM(paid)`) → `PUT /api/admin/config` → `POST /api/admin/settlements/{ownerId}/pay`.

---

## 7. Behavioral Invariants (Derived from Actual Code)

These invariants can drive **AURA-Ops anomaly detection, invariant checking, and post-remediation verification**:

| ID | Invariant | Source Evidence |
| :--- | :--- | :--- |
| **INV-1** | For any `(showtime_id, seat_no)`, at most **1** row exists in `seat_lock`, and every non-`CANCELLED` booking has a matching `seat_lock` row (and zero locks remain for `CANCELLED` bookings). | `SeatLock.java:17-28`, `BookingService.java:128-132,193-197` |
| **INV-2** | For every `booking_group`, all `booking` rows share the same `cust_id`, `showtime_id`, `status`, and `payment_reference`; `booking_ref == booking_group + "_" + seat_no`. | `BookingService.java:110-137` |
| **INV-3** | Every `payment_order` with `status = PAID` has a non-null `razorpay_payment_id` and `booking_group` matching rows in `booking`, and `amount_paise == quote.totalAmount * 100`. | `PaymentService.java:46-51,98-115` |
| **INV-4** | Every `payment_order` whose `confirm-paid` fails after capture must reach `status = REFUNDED` with non-null `refund_id` (currently violated by `@Transactional` rollback bug — §4.1 #1). | `PaymentService.java:117-138` |
| **INV-5** | Every `CANCELLED` booking must satisfy `cancelled_at <= show_date_time - 2h`. | `BookingService.java:185-189`, `application.yml:38` |
| **INV-6** | Public gateway routes must never return non-`404` for paths containing `"/internal/"`. | `InternalPathBlockFilter.java:23-27` |
| **INV-7** | Unapproved owners (`is_active = false`) must never receive JWT tokens from `/api/auth/owner/login`. | `OwnerAuthService.java:76` |
| **INV-8** | For a given `(theater_id, screen, show_date)`, no two showtimes overlap in `[start, start + duration)`. | `ShowtimeService.java:127-139` |
| **INV-9** | At most **1** `review` row per `booking_id`, with `1 <= rating <= 5`. | `Review.java:7`, `AddReviewRequest.java` |
| **INV-10** | `POST /api/admin/settlements/{ownerId}/pay` must satisfy `sum(paid) <= ownerShare` (currently unenforced — §4.1 #8). | `SettlementService.java:59-67,85-100` |
| **INV-11** | `ScreenLayout` `total_seat_count` equals the sum of row seat counts in `layout_json`, and every row category exists in `seat_category` for `(theater_id, screen_name)`. | `ScreenLayoutService.java:55-73` |

---

## 8. Candidate Read-Only Diagnostic Probes (For Active Uncertainty-Guided RCA)

Low-risk, non-mutating probes AURA-Ops can invoke to narrow down hypotheses during an incident:

1. **TCP port / process liveness probes:** Check ports `3306`, `8080`–`8086`, `5173`/`80`.
2. **Gateway routing & filter probe:** `GET /api/bookings/internal/active-count` via `:8080` (expect `404` from `InternalPathBlockFilter`); `GET /api/catalog/movies/featured` (verifies `api-gateway` → `catalog-service` → `mysql` → `booking-service` chain).
3. **Lightweight unauthenticated service probes:**
   - `catalog-service`: `GET :8082/api/catalog/theaters` (DB only, avoids N+1 HTTP calls to `booking-service` unlike `/movies`)
   - `booking-service`: `GET :8083/api/bookings/booked-seats?showtimeId=<id>` (DB only) and `GET :8083/api/bookings/movies/<id>/reviews` (DB only)
   - *Future (after Phase 1 Actuator):* `/actuator/health`, `/actuator/prometheus`, HikariCP active/pending connection gauges, HTTP latency/5xx percentiles.
4. **Database consistency probes (read-only SQL):**
   - Orphan `seat_lock` count (`LEFT JOIN booking` where `status = 'CANCELLED'` or missing)
   - Stuck `payment_order` count (`status = 'CREATED'` older than threshold, or `PAID` without `booking_group`)
   - MySQL `SHOW PROCESSLIST`, `Threads_connected`, InnoDB lock wait stats (`information_schema.innodb_trx`)
5. **External dependency reachability probes (read-only):** DNS/TCP check to `smtp.gmail.com:587`, `api.razorpay.com:443`, Azure Blob endpoint (when configured).
6. **Configuration integrity probes (no secrets printed):** Verify required env keys exist, `JWT_SECRET` length ≥ 32 bytes (boolean), consistent across services, `DB_POOL_SIZE` value, `MAIL_DEV_MODE` flag.
7. **JMX probes (when launched via `.vscode/launch.json`):** Heap usage, GC pause time, live thread count / deadlocks on ports `55724`, `55729`, `55743`, `55757`, `55787`.

---

## 9. Candidate Safe & Reversible Recovery Actions

Actions suitable for AURA-Ops **verified remediation** (ordered from lowest to highest blast radius; every action requires pre-check, execution, and post-remediation invariant verification):

1. **Single-service graceful restart** (process or container): Safe for stateless services (`api-gateway`, `notification-service`) and recoverable for DB-backed services since all state is in MySQL. Reversible via rollback image/JAR or re-restart.
2. **Traffic shedding / temporary gateway route disable or rate-limit tightening:** Pause failing optional fan-out paths (e.g., `/api/admin/dashboard` or `/api/catalog/movies/featured` N+1 storm) without taking down core booking.
3. **Graceful timeout / circuit-breaker toggle (once added in Phase 1):** Temporarily fail-fast on non-critical dependencies (`ratingClient`, `notification-service`) to stop HikariCP starvation and thread exhaustion.
4. **HikariCP pool / JVM flag tuning rollback:** Revert `DB_POOL_SIZE` or `-Xmx` / GC parameter overrides to last-known-good baseline configuration.
5. **Idempotent stale-lock cleanup (dry-run verified, DB backup/snapshot first):** Release strictly orphaned `seat_lock` rows whose linked `booking.status = 'CANCELLED'` (reversible by logging deleted rows to an audit table before delete).
6. **Feature-flag / config rollback:** e.g., restore previous `commission_config` or `razorpay_config` snapshot (encrypted) from backup table; toggle `MAIL_DEV_MODE` only in non-production test environments.
7. **Never auto-execute without human approval:** Destructive DB schema drops, automatic payment refunds/charges against live Razorpay, changing `JWT_SECRET` or `ENCRYPTION_MASTER_KEY`, or bulk user/booking deletions.
