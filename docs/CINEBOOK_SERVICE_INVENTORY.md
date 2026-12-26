# MyCineBook — Service Inventory & Technical Specification

> **Inspection Basis:** Direct static inspection of `MyCineBook/` source files, `pom.xml`, `application.yml`, `Dockerfile`, `docker-compose.yml`, and `.github/workflows/deploy.yml`.  
> **Security Note:** `.env` values were **not** read; no secrets appear in this document.

---

## 1. High-Level Service Matrix

| # | Service | Language / Framework | Default Port (`Dockerfile` / `.env` key) | DB / Storage | Gateway Route | Health Endpoint Active? |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: |
| 1 | `api-gateway` | Java `21`, Spring Boot `3.3.5`, Spring Cloud Gateway `4.1.5` (`2023.0.3`), JJWT `0.12.6` | `8080` (`GATEWAY_PORT`) | None | Entry point | **No** (Actuator missing) |
| 2 | `auth-service` | Java `21`, Spring Boot `3.3.5`, Web, Data JPA, Security, Validation, Mail, JJWT `0.12.6`, MySQL | `8081` (`AUTH_SERVICE_PORT`) | MySQL (`AUTH_DB_NAME`) | `/api/auth/**` | **No** (Actuator missing) |
| 3 | `catalog-service` | Java `21`, Spring Boot `3.3.5`, Web, Data JPA, Security, Validation, JJWT `0.12.6`, MySQL, Azure Blob `12.25.1` | `8082` (`CATALOG_SERVICE_PORT`) | MySQL (`CATALOG_DB_NAME`) + Azure Blob | `/api/catalog/**` | **No** (Actuator missing) |
| 4 | `booking-service` | Java `21`, Spring Boot `3.3.5`, Web, Data JPA, Security, Validation, JJWT `0.12.6`, MySQL | `8083` (`BOOKING_SERVICE_PORT`) | MySQL (`BOOKING_DB_NAME`) | `/api/bookings/**` | **No** (Actuator missing) |
| 5 | `payment-service` | Java `21`, Spring Boot `3.3.5`, Web, Data JPA, Security, Validation, JJWT `0.12.6`, MySQL | `8084` (`PAYMENT_SERVICE_PORT`) | MySQL (`PAYMENT_DB_NAME`) | `/api/payments/**` | **No** (Actuator missing) |
| 6 | `notification-service` | Java `21`, Spring Boot `3.3.5`, Web, Mail, Validation | `8085` (`NOTIFICATION_SERVICE_PORT`) | None | **None** (internal only) | **No** (Actuator missing) |
| 7 | `admin-service` | Java `21`, Spring Boot `3.3.5`, Web, Data JPA, Security, Validation, JJWT `0.12.6`, MySQL | `8086` (`ADMIN_SERVICE_PORT`) | MySQL (`ADMIN_DB_NAME`) | `/api/admin/**` | **No** (Actuator missing) |
| 8 | `cinebook-frontend` | React `19.0.0`, Vite `6.0.0`, React Router `7.1.0`, Axios `1.7.9`, Tailwind CSS `4.0.0`, Nginx (prod) | `80` (Docker) / `5173` (Vite dev) | Browser `localStorage` | Calls `api-gateway` | N/A |
| 9 | `mysql-db` | MySQL `8.0` (`mysql:8.0`) | `3306` (`DB_PORT`) | Docker volume `db_data` | Internal | Yes (`mysqladmin ping`) |

### Shared Dependency Notes (Verified in each `pom.xml`)

- **Common Spring Boot parent:** `spring-boot-starter-parent:3.3.5`, `<java.version>21</java.version>`.
- **Deliberate Gateway pinning** (`MyCineBook/api-gateway/pom.xml:21-29,44-48`): `spring-cloud.version=2023.0.3` and explicit `spring-cloud-gateway-server=4.1.5` to prevent runtime `NoSuchMethodError` on `HttpHeaders.headerSet()` with Spring Framework `6.1.14`.
- **Inconsistent `dotenv` usage:** `me.paulschwarz:springboot3-dotenv:5.1.0` is **enabled** in `catalog-service`, `booking-service`, `payment-service`, and `notification-service` (redundant with `spring.config.import` in `application.yml`), **commented out** in `auth-service` and `admin-service`, and **absent** in `api-gateway`.
- **Intentional minimal deps:**
  - `payment-service/pom.xml:49-51` avoids `razorpay-java` SDK and calls `api.razorpay.com` directly via `RestClient`.
  - `notification-service/pom.xml:38-40` omits `spring-security`/JWT and uses a plain servlet filter (`InternalApiKeyFilter`).
- **Missing across all 7 backend `pom.xml` files:** `spring-boot-starter-actuator`, `micrometer-registry-prometheus`, OpenTelemetry / Micrometer Tracing, Resilience4j / circuit breakers, and any logging aggregator appender.
- **Devtools:** `spring-boot-devtools` is included (`optional=true`, `runtime`) in `auth`, `catalog`, `booking`, `payment`, `notification`, and `admin` services.

---

## 2. Containerization, Compose & CI/CD

### 2.1 Dockerfiles

| File | Build Stage | Runtime Stage | Exposed Port | Notes |
| :--- | :--- | :--- | :---: | :--- |
| `MyCineBook/api-gateway/Dockerfile` | `maven:3.9.6-eclipse-temurin-21-alpine` (`mvn clean package -DskipTests`) | `eclipse-temurin:21-jre-alpine` | `8080` | No JVM memory flags, no `HEALTHCHECK`, runs as root |
| `MyCineBook/auth-service/Dockerfile` | Same | Same | `8081` | Stale copy-paste comment on `L24` mentions `admin-service` / `8083` |
| `MyCineBook/catalog-service/Dockerfile` | Same | Same | `8082` | Stale comment on `L24` |
| `MyCineBook/booking-service/Dockerfile` | Same | Same | `8083` | Stale comment on `L24` |
| `MyCineBook/payment-service/Dockerfile` | Same | Same | `8084` | Stale comment on `L24` |
| `MyCineBook/notification-service/Dockerfile` | Same | Same | `8085` | Stale comment on `L24` |
| `MyCineBook/admin-service/Dockerfile` | Same | Same | `8086` | Stale comment on `L24` |
| `MyCineBook/cinebook-frontend/Dockerfile` | `node:20-alpine` (`npm ci && npm run build`, `ARG VITE_API_BASE_URL`) | `nginx:alpine` | `80` | **Missing custom `nginx.conf`** (`try_files $uri $uri/ /index.html;`) — direct loads/refreshes on SPA routes return 404 |

### 2.2 Docker Compose (`MyCineBook/docker-compose.yml`)

- Defines 9 containers: `cinebook-mysql`, `cinebook-api-gateway`, `cinebook-auth-service`, `cinebook-catalog-service`, `cinebook-booking-service`, `cinebook-payment-service`, `cinebook-notification-service`, `cinebook-admin-service`, `cinebook-frontend`.
- Uses `version: '3.8'` (deprecated attribute in modern Compose).
- **Only `mysql-db` has a `healthcheck`** (`mysqladmin ping -h localhost`, `interval: 10s`, `timeout: 5s`, `retries: 5`). None of the 7 Java services or frontend have container healthchecks or `restart` policies (only `mysql-db` has `restart: always`).
- **Dependency ordering:** `auth`, `catalog`, `booking`, `payment`, and `admin` wait for `mysql-db: condition: service_healthy`. `api-gateway` only has `depends_on: mysql-db` (no `condition`, and does not even use MySQL). `frontend` only has `depends_on: api-gateway`.
- **Minor typo (`docker-compose.yml:82`):** `UPLOADS_DIR=${UPLOADS_DIR:- /uploads}` has a leading space after `:-`.
- **Missing `build.args.VITE_API_BASE_URL`:** `frontend` build in `docker-compose.yml:179-185` does not pass `VITE_API_BASE_URL`.
- **No resource limits** (`mem_limit` / `deploy.resources.limits`) and **no custom Docker network** (uses default compose network).

### 2.3 CI/CD (`MyCineBook/.github/workflows/deploy.yml`)

- Triggers on push to `main` and `workflow_dispatch`.
- Matrix builds and pushes all 8 app images (excluding MySQL) to `ghcr.io/<owner>/<service>:{latest,<sha>}`.
- Passes `VITE_API_BASE_URL=https://api-gateway.salmonocean-c66e1297.eastasia.azurecontainerapps.io` as a build arg to all matrix builds (used only by `cinebook-frontend`).
- Deploys each image to **Azure Container Apps** (`resourceGroup: student-microservices-rg`).
- No test/lint/SAST step before build/push.

---

## 3. Complete HTTP Endpoint Inventory

All backend services wrap responses in `ApiResponse<T>`: `{ "success": boolean, "message": string, "data": T }`.

### 3.1 `api-gateway` (`MyCineBook/api-gateway/src/main/resources/application.yml:27-51`)

No `@RestController`. Proxies routes via Spring Cloud Gateway (no `StripPrefix`):

| Route ID | Predicate | Target URI | Notes |
| :--- | :--- | :--- | :--- |
| `auth-service` | `/api/auth/**` | `${AUTH_SERVICE_URL}` | Global filters apply |
| `catalog-service` | `/api/catalog/**` | `${CATALOG_SERVICE_URL}` | Global filters apply |
| `booking-service` | `/api/bookings/**` | `${BOOKING_SERVICE_URL}` | `/internal/` blocked by `InternalPathBlockFilter` |
| `payment-service` | `/api/payments/**` | `${PAYMENT_SERVICE_URL}` | Global filters apply |
| `admin-service` | `/api/admin/**` | `${ADMIN_SERVICE_URL}` | Global filters apply |
| *(none)* | — | `notification-service` | Explicitly unrouted (`application.yml:53-54`) |

Global filters: `InternalPathBlockFilter` (order `-200`, returns `404` if path contains `"/internal/"`), `JwtValidationFilter` (order `-100`, validates Bearer `type=access` token when present; passes absent header through).

### 3.2 `auth-service` (Base port `8081`)

| Method | Path | Controller (Line) | Auth / Role | Rate Limit | Notes / Response `data` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/customer/register` | `CustomerAuthController.java:28-37` | `permitAll` | `10 / 5m` | Stores OTP payload; `{ devOtp }` if `dev-mode` |
| `POST` | `/api/auth/customer/verify-otp` | `CustomerAuthController.java:39-43` | `permitAll` | None | Creates `Customer` (`isVerified=true`), returns `AuthResponse` |
| `POST` | `/api/auth/customer/resend-otp/{purpose}` | `CustomerAuthController.java:45-51` | `permitAll` | None | Query `?email=`; forwards arbitrary `purpose` |
| `POST` | `/api/auth/customer/login` | `CustomerAuthController.java:53-61` | `permitAll` | `10 / 5m` | Returns `AuthResponse` (`role=CUSTOMER`) |
| `POST` | `/api/auth/customer/forgot-password` | `CustomerAuthController.java:63-69` | `permitAll` | None | Returns `{ devOtp }` only if email exists & `dev-mode` |
| `POST` | `/api/auth/customer/verify-reset-otp` | `CustomerAuthController.java:71-75` | `permitAll` | None | Returns `{ resetToken }` (15-min JWT) |
| `POST` | `/api/auth/customer/reset-password` | `CustomerAuthController.java:77-81` | `permitAll` | None | Updates BCrypt password |
| `POST` | `/api/auth/owner/register` | `OwnerAuthController.java:28-33` | `permitAll` | None | Missing `confirmPassword` check |
| `POST` | `/api/auth/owner/verify-otp` | `OwnerAuthController.java:35-39` | `permitAll` | None | Creates `TheaterOwner` (`isActive=false`), no tokens |
| `POST` | `/api/auth/owner/login` | `OwnerAuthController.java:41-49` | `permitAll` | `10 / 5m` | Requires `isActive=true`; returns `AuthResponse` |
| `POST` | `/api/auth/owner/forgot-password` | `OwnerAuthController.java:50-55` | `permitAll` | None | `{ devOtp }` or `{}` |
| `POST` | `/api/auth/owner/verify-reset-otp` | `OwnerAuthController.java:57-61` | `permitAll` | None | `{ resetToken }` (15-min JWT, no role claim) |
| `POST` | `/api/auth/owner/reset-password` | `OwnerAuthController.java:63-67` | `permitAll` | None | Updates BCrypt password |
| `GET` | `/api/auth/owner/me` | `OwnerAuthController.java:70-73` | `ROLE_OWNER` | None | `{ ownerId }` |
| `POST` | `/api/auth/admin/login` | `AdminAuthController.java:36-44` | `permitAll` | `5 / 10m` | Returns `AuthResponse` (`role=ADMIN`) |
| `PUT` | `/api/auth/admin/change-password` | `AdminAuthController.java:46-52` | `ROLE_ADMIN` | None | Validates current & confirm password |
| `GET` | `/api/auth/admin/owners/pending` | `AdminAuthController.java:54-57` | `ROLE_ADMIN` | None | **Leaks `passwordHash`** (raw `TheaterOwner` entity) |
| `GET` | `/api/auth/admin/owners/active` | `AdminAuthController.java:59-65` | `ROLE_ADMIN` | None | `List<AdminOwnerDto>` |
| `POST` | `/api/auth/admin/owners/{ownerId}/approve` | `AdminAuthController.java:67-71` | `ROLE_ADMIN` | None | Sets `isActive=true`, sends approval email |
| `GET` | `/api/auth/admin/stats` | `AdminAuthController.java:73-81` | `ROLE_ADMIN` | None | `AdminAuthStatsDto` |
| `POST` | `/api/auth/refresh` | `TokenController.java:27-49` | `permitAll` | None | Body `{ refreshToken }`; returns `{ accessToken }` only |

*Source dir:* `MyCineBook/auth-service/src/main/java/com/cinebook/auth/controller/`

### 3.3 `catalog-service` (Base port `8082`)

| Method | Path | Controller (Line) | Auth / Role | Notes / Response `data` |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/catalog/movies/featured` | `PublicCatalogController.java:25-28` | `permitAll` | Top 8 active movies |
| `GET` | `/api/catalog/movies` | `PublicCatalogController.java:30-33` | `permitAll` | Optional `?q=` search (title/genre) |
| `GET` | `/api/catalog/movies/{movieId}` | `PublicCatalogController.java:35-38` | `permitAll` | Active only; price range + showtimes + rating |
| `GET` | `/api/catalog/theaters` | `PublicCatalogController.java:40-43` | `permitAll` | Active theaters + movie count |
| `GET` | `/api/catalog/theaters/nearby` | `PublicCatalogController.java:45-50` | `permitAll` | `?lat=&lng=&radius=50` (Haversine) |
| `GET` | `/api/catalog/theaters/map` | `PublicCatalogController.java:52-55` | `permitAll` | Geo theaters + up to 5 movies |
| `GET` | `/api/catalog/showtimes/{showtimeId}` | `PublicCatalogController.java:57-60` | `permitAll` | Movie, theater, layout JSON, `catPrices` |
| `GET` | `/api/catalog/owner/dashboard` | `OwnerCatalogController.java:43-49` | `ROLE_OWNER` | Owner's theaters & movies |
| `GET` | `/api/catalog/owner/theaters` | `OwnerCatalogController.java:51-54` | `ROLE_OWNER` | Owner's theaters |
| `POST` | `/api/catalog/owner/theaters` | `OwnerCatalogController.java:56-60` | `ROLE_OWNER` | Returns `{ theaterId }` |
| `GET` | `/api/catalog/owner/movies` | `OwnerCatalogController.java:62-65` | `ROLE_OWNER` | Owner's movies |
| `POST` | `/api/catalog/owner/movies` | `OwnerCatalogController.java:67-72` | `ROLE_OWNER` | Returns `{ movieId }` |
| `PATCH` | `/api/catalog/owner/movies/{movieId}/toggle` | `OwnerCatalogController.java:74-78` | `ROLE_OWNER` | Flips `isActive` |
| `POST` | `/api/catalog/owner/movies/{movieId}/poster` | `OwnerCatalogController.java:82-88` | `ROLE_OWNER` | Multipart `file` → Azure Blob (`10MB` max) |
| `GET` | `/api/catalog/owner/movies/{movieId}/showtimes` | `OwnerCatalogController.java:90-93` | `ROLE_OWNER` | Past & future showtimes |
| `POST` | `/api/catalog/owner/movies/{movieId}/showtimes` | `OwnerCatalogController.java:95-100` | `ROLE_OWNER` | Validates past date & overlap (`409`) |
| `GET` | `/api/catalog/owner/theaters/{theaterId}/screen-layout` | `OwnerCatalogController.java:102-105` | `ROLE_OWNER` | All screen layouts + categories |
| `PUT` | `/api/catalog/owner/theaters/{theaterId}/screen-layout` | `OwnerCatalogController.java:107-116` | `ROLE_OWNER` | Conflict check vs `booking-service` unless `forceSave` |
| `GET` | `/api/catalog/admin/theaters` | `AdminCatalogController.java:29-35` | `ROLE_ADMIN` | `List<AdminTheaterDto>` |
| `GET` | `/api/catalog/admin/stats` | `AdminCatalogController.java:37-40` | `ROLE_ADMIN` | `AdminCatalogStatsDto` |

*Source dir:* `MyCineBook/catalog-service/src/main/java/com/cinebook/catalog/controller/`

### 3.4 `booking-service` (Base port `8083`)

| Method | Path | Controller (Line) | Auth / Role | Notes / Response `data` |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/bookings/booked-seats` | `BookingController.java:28-31` | `permitAll` | `?showtimeId=`; sorted seat list from `booking` |
| `POST` | `/api/bookings/internal/quote` | `BookingController.java:33-36` | `ROLE_INTERNAL_SERVICE` | Called by `payment-service` |
| `POST` | `/api/bookings/quote` | `BookingController.java:37-40` | `ROLE_CUSTOMER` | Server-side seat quote |
| `GET` | `/api/bookings/my` | `BookingController.java:49-52` | `ROLE_CUSTOMER` | Grouped by `bookingGroup`; triggers `autoMarkWatched` |
| `GET` | `/api/bookings/{bookingId}` | `BookingController.java:54-57` | `ROLE_CUSTOMER` | Group rollup (skips `autoMarkWatched`) |
| `POST` | `/api/bookings/{bookingId}/cancel` | `BookingController.java:59-63` | `ROLE_CUSTOMER` | `>= 2h` before showtime; releases `seat_lock` |
| `GET` | `/api/bookings/internal/active-count` | `InternalBookingController.java:23-27` | `ROLE_INTERNAL_SERVICE` | `?theaterId=&screen=`; returns `ApiResponse<{count}>` |
| `POST` | `/api/bookings/internal/confirm-paid` | `InternalBookingController.java:30-35` | `ROLE_INTERNAL_SERVICE` | Creates `booking` + `seat_lock`; sends email |
| `POST` | `/api/bookings/{bookingId}/reviews` | `ReviewController.java:24-29` | `ROLE_CUSTOMER` | Rating `1–5`; 1 per `booking_id` |
| `GET` | `/api/bookings/movies/{movieId}/reviews` | `ReviewController.java:32-35` | `permitAll` | Reviews + `totalReviews` + `averageRating` |
| `GET` | `/api/bookings/admin/stats` | `AdminBookingController.java:25-28` | `ROLE_ADMIN` | `CONFIRMED`/`WATCHED` count & revenue |
| `GET` | `/api/bookings/admin/recent` | `AdminBookingController.java:30-35` | `ROLE_ADMIN` | Top 10 recent bookings |
| `GET` | `/api/bookings/admin/earnings-by-theater` | `AdminBookingController.java:40-47` | `ROLE_ADMIN` | `?theaterIds=`; filters `paymentMethod='razorpay'` |

*(Commented-out legacy `POST /api/bookings` cash booking remains in `BookingController.java:42-47`.)*  
*Source dir:* `MyCineBook/booking-service/src/main/java/com/cinebook/booking/controller/`

### 3.5 `payment-service` (Base port `8084`)

| Method | Path | Controller (Line) | Auth / Role | Notes / Response `data` |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/payments/razorpay/create-order` | `PaymentController.java:26-30` | `ROLE_CUSTOMER` | Quotes via `booking-service`, creates Razorpay order |
| `POST` | `/api/payments/razorpay/verify` | `PaymentController.java:32-36` | `ROLE_CUSTOMER` | HMAC verify → `confirm-paid` → auto-refund on error |
| `GET` | `/api/payments/admin/config` | `AdminPaymentConfigController.java:22-26` | `ROLE_ADMIN` | `{ keyId, configured }` (secret never returned) |
| `PUT` | `/api/payments/admin/config` | `AdminPaymentConfigController.java:28-32` | `ROLE_ADMIN` | Encrypts secret with AES-256-GCM |

*Source dir:* `MyCineBook/payment-service/src/main/java/com/cinebook/payment/controller/`

### 3.6 `notification-service` (Base port `8085`, internal only)

| Method | Path | Controller (Line) | Auth | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/notifications/booking-confirmation` | `NotificationController.java:22-26` | `X-Internal-Api-Key` (`InternalApiKeyFilter`) | Sends HTML email via Gmail SMTP; **returns HTTP `200` even on failure** |

*Source:* `MyCineBook/notification-service/src/main/java/com/cinebook/notification/controller/NotificationController.java`

### 3.7 `admin-service` (Base port `8086`)

| Method | Path | Controller (Line) | Auth / Role | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/admin/config` | `AdminConfigController.java:22-25` | `ROLE_ADMIN` | `{ commissionPct }` |
| `PUT` | `/api/admin/config` | `AdminConfigController.java:27-31` | `ROLE_ADMIN` | `0.0–100.0` |
| `GET` | `/api/admin/dashboard` | `AdminDashboardController.java:21-24` | `ROLE_ADMIN` | Aggregates 5 sequential HTTP calls |
| `GET` | `/api/admin/settlements` | `AdminSettlementController.java:19-22` | `ROLE_ADMIN` | Aggregates 3 sequential HTTP calls + local sums |
| `POST` | `/api/admin/settlements/{ownerId}/pay` | `AdminSettlementController.java:24-28` | `ROLE_ADMIN` | Inserts new `PAID` settlement row |

*Source dir:* `MyCineBook/admin-service/src/main/java/com/cinebook/admin/controller/`

### 3.8 `cinebook-frontend` Routes (`MyCineBook/cinebook-frontend/src/App.jsx:24-75`)

- **Public:** `/`, `/movies`, `/movies/:movieId`, `/theaters`, `/login`, `/register`, `/forgot-password`, `*` (NotFound)
- **Customer (`ProtectedRoute(['CUSTOMER'])`):** `/book/:showtimeId`, `/booking-confirmed`, `/my-bookings`
- **Owner (`ProtectedRoute(['OWNER'])`):** `/owner`
- **Admin (`ProtectedRoute(['ADMIN'])`):** `/admin`

*Frontend API client mismatch:* `GET/PUT /api/payments/admin/config` exists in `payment-service` but has no caller in `cinebook-frontend/src/api/`.

---

## 4. Database Ownership & Schema Inventory

All 5 stateful services use `spring.jpa.hibernate.ddl-auto: update` and MySQL JDBC URLs with `createDatabaseIfNotExist=true&useSSL=true&requireSSL=true&verifyServerCertificate=false&allowPublicKeyRetrieval=true&serverTimezone=UTC` (`MyCineBook/*/src/main/resources/application.yml`). There are **no cross-database foreign keys** and **no Flyway/Liquibase migrations**.

| Database (Env Var) | Owning Service | Table | Primary Key | Unique Constraints / Indexes | Cross-Service IDs (No FK) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `AUTH_DB_NAME` | `auth-service` | `admin` | `admin_id` (IDENTITY) | `email` UNIQUE | — |
| `AUTH_DB_NAME` | `auth-service` | `customer` | `cust_id` (IDENTITY) | `email` UNIQUE | — |
| `AUTH_DB_NAME` | `auth-service` | `theater_owner` | `owner_id` (IDENTITY) | `email` UNIQUE | — |
| `AUTH_DB_NAME` | `auth-service` | `otp_store` | `id` (IDENTITY) | None | — |
| `CATALOG_DB_NAME` | `catalog-service` | `theater` | `theater_id` (IDENTITY) | None | `owner_id` → `auth.theater_owner` |
| `CATALOG_DB_NAME` | `catalog-service` | `movie` | `movie_id` (IDENTITY) | None (`@ManyToOne` FK `theater_id`) | — |
| `CATALOG_DB_NAME` | `catalog-service` | `showtime` | `showtime_id` (IDENTITY) | None (`@ManyToOne` FK `movie_id`) | — |
| `CATALOG_DB_NAME` | `catalog-service` | `screen_layout` | `layout_id` (IDENTITY) | UNIQUE `(theater_id, screen_name)` | `theater_id` (no JPA FK) |
| `CATALOG_DB_NAME` | `catalog-service` | `seat_category` | `cat_id` (IDENTITY) | None | `theater_id` (no JPA FK) |
| `BOOKING_DB_NAME` | `booking-service` | `booking` | `booking_id` (IDENTITY) | `booking_ref` UNIQUE; indexes `idx_booking_cust`, `idx_booking_group`, `idx_booking_showtime` | `cust_id`, `movie_id`, `theater_id`, `showtime_id` |
| `BOOKING_DB_NAME` | `booking-service` | `seat_lock` | Composite `(showtime_id, seat_no)` | PK enforces single lock per seat/showtime | `booking_id`, `showtime_id` |
| `BOOKING_DB_NAME` | `booking-service` | `review` | `review_id` (IDENTITY) | UNIQUE `(booking_id)` | `booking_id`, `cust_id`, `movie_id` |
| `PAYMENT_DB_NAME` | `payment-service` | `payment_order` | `payment_order_id` (IDENTITY) | `razorpay_order_id` UNIQUE; `@Index` column-name mismatch (`custId`/`razorpayOrderId` vs `cust_id`/`razorpay_order_id`) | `cust_id`, `movie_id`, `showtime_id`, `booking_group` |
| `PAYMENT_DB_NAME` | `payment-service` | `razorpay_config` | `id` (singleton `1`) | PK | — |
| `ADMIN_DB_NAME` | `admin-service` | `commission_config` | `id` (singleton `1`) | PK | — |
| `ADMIN_DB_NAME` | `admin-service` | `settlement` | `settlement_id` (IDENTITY) | None | `owner_id` → `auth.theater_owner` |

*Entity source directories:* `MyCineBook/<service>/src/main/java/com/cinebook/<pkg>/entity/`.
*Note:* `api-gateway` and `notification-service` are completely stateless (no database).
*Note:* `booking-service` is the only service with an explicit Hikari pool setting (`spring.datasource.hikari.maximum-pool-size: ${DB_POOL_SIZE}`, `booking-service/src/main/resources/application.yml:15-18`).

---

## 5. Health-Check Endpoints Audit

| Component | Configured / Permitted | Actually Exposed at Runtime? | Evidence |
| :--- | :--- | :---: | :--- |
| `api-gateway` | `management.endpoints.web.exposure.include: health` (`application.yml:64-68`) | **No (404)** | `spring-boot-starter-actuator` absent in `api-gateway/pom.xml` |
| `auth-service` | `.requestMatchers(..., "/actuator/health").permitAll()` (`SecurityConfig.java:62`) | **No (404)** | Absent in `auth-service/pom.xml` |
| `catalog-service` | `.requestMatchers(..., "/actuator/health").permitAll()` (`SecurityConfig.java:40`) | **No (404)** | Absent in `catalog-service/pom.xml` |
| `booking-service` | `.requestMatchers(..., "/actuator/health").permitAll()` (`SecurityConfig.java:44`) | **No (404)** | Absent in `booking-service/pom.xml` |
| `payment-service` | `.requestMatchers(..., "/actuator/health").permitAll()` (`SecurityConfig.java:34`) | **No (404)** | Absent in `payment-service/pom.xml` |
| `notification-service` | URI bypass check `/actuator/health` (`InternalApiKeyFilter.java:31-34`) | **No (404)** | Absent in `notification-service/pom.xml` (+ dead check; filter maps only `/api/notifications/*`) |
| `admin-service` | `.requestMatchers(..., "/actuator/health").permitAll()` (`SecurityConfig.java:36`) | **No (404)** | Absent in `admin-service/pom.xml` |
| `mysql-db` | Docker `healthcheck: ["CMD", "mysqladmin", "ping", "-h", "localhost"]` | **Yes (Docker only)** | `MyCineBook/docker-compose.yml:17-21` |
