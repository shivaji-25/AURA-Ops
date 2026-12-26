from __future__ import annotations

from datetime import datetime, timezone
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


def ensure_utc_iso(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class DependencyStatus(BaseModel):
    mysql: str
    prometheus: str
    loki: str
    tempo: str


class HealthResponse(BaseModel):
    status: str
    version: str
    service: str
    dependencies: DependencyStatus
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
