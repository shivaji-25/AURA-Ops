# AURA-Ops — Phase 4 Backend Architecture (`BACKEND_ARCHITECTURE.md`)

> **Last Updated:** 2026-12-24  
> **Phase:** Phase 4 — FastAPI Backend Foundation (**Complete & Verified**)  
> **Bind Address (Local Default):** `http://127.0.0.1:8000` (Swagger UI: `http://127.0.0.1:8000/docs`)

---

## 1. Modular Directory Layout

```text
backend/
├── app/
│   ├── main.py                      # App factory, lifespan (DB check + idempotent registry sync), request-ID middleware, CORS
│   ├── core/
│   │   ├── config.py                # Pydantic Settings (.env, loopback host, MySQL pool, telemetry URLs, JWT settings)
│   │   ├── security.py              # Stdlib HS256 JWT (iss/aud/exp verified), RBAC dependencies, SHA-256 chain helper
│   │   ├── redaction.py             # Centralized PII/secret scrubber (JWT, passwords, OTPs, Razorpay keys, emails)
│   │   ├── logging.py               # Structured JSON UTC logging with request_id correlation
│   │   └── errors.py                # Standard error envelope + FastAPI exception handlers
│   ├── database/
│   │   ├── base.py                  # SQLAlchemy 2.0 DeclarativeBase + portable PK_BIGINT / UTC_DATETIME types
│   │   └── connection.py            # Pooled MySQL engine (pool_pre_ping), SessionLocal, get_db, ping_database()
│   ├── models/                      # ORM entities: Service, Incident, EvidenceReference, AuditEvent
│   ├── schemas/                     # Typed Pydantic v2 DTOs & UTC ISO serialization
│   ├── repositories/                # Data access (AuditRepository is strictly append-only)
│   ├── adapters/                    # Independent HTTPX adapters (http_base, prometheus, loki, tempo)
│   ├── normalization/               # Unified NormalizedSignal representation (missing -> None, never 0)
│   ├── services/                    # ServiceRegistryService, TelemetryService, EvidenceService, IncidentService, AuditService
│   └── api/
│       ├── deps.py                  # FastAPI dependency injection & RBAC guards
│       └── routes/                  # health, services, telemetry, evidence, incidents, audit
├── migrations/
│   ├── env.py                       # Alembic environment
│   └── versions/0001_phase4_foundation.py
├── alembic.ini
├── requirements.txt
├── .env.example
└── .env                             # Gitignored local runtime secrets (never committed)
```

---

## 2. Layer Diagram

```mermaid
flowchart LR
    Client["Client / Swagger UI"] --> MW["Request-ID + CORS + Auth/RBAC"]
    MW --> Routes["REST Routers (/health, /api/v1/*)"]
    Routes --> Svc["Business Services"]
    Svc --> Repo["Repositories (SQLAlchemy 2.0)"]
    Repo --> DB[("MySQL aura_ops (aura_ops_app least-priv)")]
    Svc --> Adapt["Telemetry Adapters (HTTPX)"]
    Adapt --> Prom["Prometheus (:9090)"]
    Adapt --> Loki["Loki (:3100)"]
    Adapt --> Tempo["Tempo (:3200)"]
    Adapt --> Norm["Normalizer + Redaction"]
```

---

## 3. Database Security & Least Privilege

- **Isolated Schema:** `aura_ops` hosted inside `cinebook-mysql` (`127.0.0.1:3307`), zero changes to `cinebook_*` schemas.
- **Dedicated User (`aura_ops_app`):**
  - `SELECT, INSERT, UPDATE, DELETE` on `aura_ops.{services, incidents, evidence_references}`
  - `SELECT, INSERT` **only** on `aura_ops.audit_events` (DB-enforced append-only)
  - `SELECT` **only** on `aura_ops.alembic_version`
  - **Zero** privileges on any `cinebook_*` database (verified via live negative SQL test).
- **Migrations:** Executed via transient `ALEMBIC_DATABASE_URL` (`0001_phase4_foundation`), never granting DDL privileges to the runtime app account.

---

## 4. Phase 4 Non-Goals (Deferred to Later Phases)

- Anomaly detection (**Phase 5**), root-cause candidate ranking & uncertainty estimation (**Phase 6**), active probes & behavioral invariants (**Phase 7+**), React dashboard (**UI phase**), and controlled fault injection experiments (**Phase 11**).
