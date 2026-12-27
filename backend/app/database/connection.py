from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from ..core.config import get_settings

AUDIT_MYSQL_LOCK_NAME = "aura_ops_audit_chain"


def _attach_audit_lock_cleanup(engine: Engine) -> None:
    """Release transaction-scoped MySQL audit advisory lock on exact pooled connection checkin.

    Ensures GET_LOCK('aura_ops_audit_chain') stays held across flush() until after the
    caller's commit()/rollback()/close() returns the connection, preventing chain forks
    without risking orphaned locks on the pool.
    """

    @event.listens_for(engine, "checkin")
    def _release_pending_audit_lock(dbapi_connection, connection_record) -> None:
        if connection_record is None or not connection_record.info.pop("aura_audit_lock_held", False):
            return
        if dbapi_connection is None:
            return
        try:
            with dbapi_connection.cursor() as cur:
                cur.execute("SELECT RELEASE_LOCK(%s)", (AUDIT_MYSQL_LOCK_NAME,))
                cur.fetchall()
        except Exception:
            pass


def _build_engine(database_url: str) -> Engine:
    settings = get_settings()
    if database_url.startswith("sqlite"):
        kwargs: dict = {
            "connect_args": {"check_same_thread": False},
            "echo": settings.db_echo,
            "future": True,
        }
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        return create_engine(database_url, **kwargs)
    engine = create_engine(
        database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle_sec,
        pool_timeout=settings.db_pool_timeout_sec,
        pool_pre_ping=True,
        echo=settings.db_echo,
        future=True,
    )
    if database_url.startswith("mysql"):
        _attach_audit_lock_cleanup(engine)
    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return _build_engine(get_settings().database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autocommit=False, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ping_database(engine: Engine | None = None) -> tuple[bool, str | None]:
    """Run lightweight SELECT 1 connectivity check against aura_ops MySQL schema."""
    target = engine or get_engine()
    try:
        with target.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        return False, type(exc).__name__
    except Exception as exc:
        return False, type(exc).__name__
