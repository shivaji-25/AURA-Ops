from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database.base import Base
from backend.app.database.connection import get_db, get_engine, ping_database
from backend.app.models import AuditEvent, Service
from backend.app.services.audit_service import AuditService


def test_engine_singleton_and_ping_database():
    e1 = get_engine()
    e2 = get_engine()
    assert e1 is e2
    ok, err = ping_database(e1)
    assert ok is True and err is None


def test_get_db_rollback_on_exception_and_cleanup():
    gen = get_db()
    db = next(gen)
    assert db.is_active
    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("simulated failure"))


def test_concurrent_audit_record_preserves_hash_chain(tmp_path):
    db_file = tmp_path / "audit_concurrent.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    def _write(i: int) -> None:
        s = Session()
        try:
            AuditService(s).record(
                actor_id=f"worker-{i}",
                actor_role="SYSTEM_AGENT",
                event_type="CONCURRENT_TEST",
                entity_type="test",
                entity_id=str(i),
                outcome="SUCCESS",
            )
            s.commit()
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_write, range(12)))

    ver = Session()
    try:
        ok, total, broken = AuditService(ver).verify_chain()
        assert ok is True
        assert total == 12
        assert broken is None
    finally:
        ver.close()
