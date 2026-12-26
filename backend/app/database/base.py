from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, BigInteger
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import DeclarativeBase


def utc_now_naive() -> datetime:
    """Return current UTC timestamp without tzinfo for consistent MySQL DATETIME(3) storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")
UTC_DATETIME = DateTime(timezone=False).with_variant(MySQLDateTime(fsp=3), "mysql")


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.0 declarative base for AURA-Ops metadata tables."""
