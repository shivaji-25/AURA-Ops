"""Shared isolated SQLite test harness for integration tests.

Ensures integration tests that mutate aura_ops state (incidents, anomalies,
evidence, RCA, diagnostics, invariants, remediation, and audit_events) use a
completely independent in-memory SQLite database and never touch the shared
MySQL aura_ops database or CineBook business schemas, while still permitting
real read-only telemetry checks against Prometheus, Loki, Tempo, and CineBook.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.database import Base
from backend.app.main import create_app


def _make_isolated_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


@contextmanager
def isolated_app_client() -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    """Yield (TestClient, SessionLocal) backed by isolated SQLite with background schedulers disabled."""
    saved_env = {
        key: os.environ.get(key)
        for key in ("HEALTH_MONITOR_ENABLED", "DETECTION_ENABLED", "INVARIANT_SCHEDULER_ENABLED")
    }
    os.environ["HEALTH_MONITOR_ENABLED"] = "false"
    os.environ["DETECTION_ENABLED"] = "false"
    os.environ["INVARIANT_SCHEDULER_ENABLED"] = "false"
    get_settings.cache_clear()
    engine, session_factory = _make_isolated_session_factory()

    try:
        app = create_app()

        def _override_db():
            db = session_factory()
            try:
                yield db
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db
        with patch("backend.app.main.get_session_factory", return_value=session_factory):
            with TestClient(app) as client:
                yield client, session_factory
    finally:
        engine.dispose()
        for key, val in saved_env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val
        get_settings.cache_clear()
