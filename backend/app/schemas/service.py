from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .common import ensure_utc_iso

CriticalityTier = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
HealthStatus = Literal["UP", "DOWN", "DEGRADED", "UNKNOWN", "RECOVERING"]


class ServiceDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: int
    name: str
    service_type: str
    port: int | None
    gateway_route: str | None
    is_internal_only: bool
    criticality_tier: str
    dependency_names: list[str]
    telemetry_sources: dict[str, Any]
    health_status: str
    health_reason: str | None = None
    health_source: str | None = None
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    telemetry_freshness: str | None = None
    last_seen_at: datetime | None
    created_at: datetime

    @field_validator("last_checked_at", "last_success_at", "last_failure_at", "last_seen_at", "created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class ServiceDetailDto(ServiceDto):
    upstream_services: list[str] = []
    downstream_services: list[str] = []


class ServiceUpdateRequest(BaseModel):
    criticality_tier: CriticalityTier | None = None
    is_internal_only: bool | None = None


class ServiceGraphEdge(BaseModel):
    source: str
    target: str
    protocol: str
    auth_mode: str
    is_optional: bool = False


class ServiceGraphDto(BaseModel):
    nodes: list[ServiceDto]
    edges: list[ServiceGraphEdge]
