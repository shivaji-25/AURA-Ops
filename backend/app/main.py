from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .adapters import PrometheusAdapter
from .api.deps import get_detection_engine, set_detection_scheduler, set_invariant_scheduler
from .api.routes import anomalies, audit, auth, diagnostics, evidence, health, incidents, invariants, rca, remediation, services, telemetry, users
from .core.config import get_settings
from .core.errors import register_exception_handlers
from .core.logging import configure_logging, request_id_ctx
from .core.security import Principal, Role
from .database import get_session_factory, ping_database
from .invariants import BusinessEvidenceCollector
from .services import (
    AnomalyService,
    AuditService,
    DetectionScheduler,
    InvariantScheduler,
    InvariantService,
    ServiceRegistryService,
    release_db_lock,
    try_acquire_db_lock,
)

logger = logging.getLogger("aura_ops.app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = get_settings()
    configure_logging(cfg.log_level)
    cfg.validate_security()

    db_ok, err = ping_database()
    if db_ok:
        # Idempotent registry sync on startup; never fails hard if Prometheus profile is off.
        session = get_session_factory()()
        try:
            prom = PrometheusAdapter(
                cfg.prometheus_url,
                timeout_sec=cfg.telemetry_timeout_sec,
                max_retries=cfg.telemetry_max_retries,
            )
            result = ServiceRegistryService(session, prometheus=prom).sync_registry(refresh_health=True)
            logger.info("Service registry synced", extra={"operation": "startup_sync", "status_code": 200, "duration_ms": 0})
            _ = result
        except Exception as exc:
            session.rollback()
            logger.warning(f"Startup registry sync deferred: {type(exc).__name__}")
        finally:
            session.close()
    else:
        logger.warning(f"MySQL aura_ops unavailable at startup: {err}")

    def _scheduled_cycle():
        session = get_session_factory()()
        try:
            prom = PrometheusAdapter(
                cfg.prometheus_url,
                timeout_sec=cfg.telemetry_timeout_sec,
                max_retries=cfg.telemetry_max_retries,
            )
            return AnomalyService(
                session,
                prometheus=prom,
                engine=get_detection_engine(),
                cooldown_sec=cfg.detection_cooldown_sec,
            ).run_detection(
                window_minutes=cfg.detection_window_minutes,
                principal=Principal(subject="detection-scheduler", role=Role.SYSTEM_AGENT),
            )
        finally:
            session.close()

    scheduler = DetectionScheduler(interval_sec=cfg.detection_interval_sec, cycle_fn=_scheduled_cycle)
    set_detection_scheduler(scheduler)
    if cfg.detection_enabled and db_ok:
        await scheduler.start()

    def _invariant_cycle():
        session = get_session_factory()()
        lock_acquired = False
        try:
            lock_acquired = try_acquire_db_lock(session)
            if not lock_acquired:
                return {"skipped_reason": "CROSS_PROCESS_LOCK_BUSY"}
            prom = PrometheusAdapter(
                cfg.prometheus_url,
                timeout_sec=cfg.telemetry_timeout_sec,
                max_retries=cfg.telemetry_max_retries,
            )
            from .invariants import ReadOnlyEvidenceDbAdapter

            ro_adapter = ReadOnlyEvidenceDbAdapter(
                enabled=cfg.aura_ro_evidence_enabled,
                host=cfg.aura_ro_db_host,
                port=cfg.aura_ro_db_port,
                username=cfg.aura_ro_db_username,
                password=cfg.aura_ro_db_password,
                database=cfg.aura_ro_db_name,
                query_timeout_seconds=cfg.aura_ro_query_timeout_seconds,
            )
            collector = BusinessEvidenceCollector(
                gateway_base_url=cfg.invariant_gateway_url,
                prometheus=prom,
                db_evidence=ro_adapter,
                timeout_sec=cfg.telemetry_timeout_sec,
            )
            evals = InvariantService(
                session,
                prometheus=prom,
                collector=collector,
                cooldown_sec=cfg.invariant_cooldown_sec,
            ).evaluate_all(
                principal=Principal(subject="invariant-scheduler", role=Role.SYSTEM_AGENT),
                trigger_source="SCHEDULER",
            )
            failed_cnt = sum(1 for e in evals if e.status == "FAILED")
            insuff_cnt = sum(1 for e in evals if e.status == "INSUFFICIENT_EVIDENCE")
            AuditService(session).record(
                actor_id="invariant-scheduler",
                actor_role=Role.SYSTEM_AGENT.value,
                event_type="INVARIANT_SCHEDULER_CYCLE",
                entity_type="invariant_scheduler",
                entity_id="global",
                outcome="SUCCESS",
                metadata={
                    "evaluated_count": len(evals),
                    "failed_count": failed_cnt,
                    "insufficient_count": insuff_cnt,
                },
            )
            session.commit()
            return {
                "evaluated_count": len(evals),
                "failed_count": failed_cnt,
                "insufficient_count": insuff_cnt,
            }
        finally:
            if lock_acquired:
                release_db_lock(session)
            session.close()

    inv_scheduler = InvariantScheduler(
        interval_sec=cfg.invariant_scheduler_interval_sec,
        enabled=cfg.invariant_scheduler_enabled,
        timeout_sec=cfg.invariant_scheduler_timeout_sec,
        cycle_fn=_invariant_cycle,
    )
    set_invariant_scheduler(inv_scheduler)
    if cfg.invariant_scheduler_enabled and db_ok:
        await inv_scheduler.start()

    try:
        yield
    finally:
        await inv_scheduler.stop()
        await scheduler.stop()


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "AURA-Ops Phase 4 Backend Foundation: modular telemetry ingestion, normalization, "
            "service registry, evidence management, incident lifecycle, and immutable auditing."
        ),
        lifespan=lifespan,
    )

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:16]}"
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                f"{request.method} {request.url.path} -> {status_code}",
                extra={
                    "operation": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_ctx.reset(token)

    app.include_router(health.router)
    app.include_router(auth.router, prefix=cfg.api_v1_prefix)
    app.include_router(users.router, prefix=cfg.api_v1_prefix)
    app.include_router(services.router, prefix=cfg.api_v1_prefix)
    app.include_router(telemetry.router, prefix=cfg.api_v1_prefix)
    app.include_router(evidence.router, prefix=cfg.api_v1_prefix)
    app.include_router(incidents.router, prefix=cfg.api_v1_prefix)
    app.include_router(audit.router, prefix=cfg.api_v1_prefix)
    app.include_router(anomalies.anomalies_router, prefix=cfg.api_v1_prefix)
    app.include_router(anomalies.detection_router, prefix=cfg.api_v1_prefix)
    app.include_router(rca.router, prefix=cfg.api_v1_prefix)
    app.include_router(diagnostics.router, prefix=cfg.api_v1_prefix)
    app.include_router(invariants.router, prefix=cfg.api_v1_prefix)
    app.include_router(remediation.router, prefix=cfg.api_v1_prefix)

    return app


app = create_app()
