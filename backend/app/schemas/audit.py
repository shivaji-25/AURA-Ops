from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from .common import ensure_utc_iso


class AuditEventDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    audit_id: int
    incident_id: int | None
    actor_id: str
    actor_role: str
    event_type: str
    entity_type: str
    entity_id: str
    outcome: str
    metadata_redacted: dict[str, Any]
    prev_hash: str | None
    event_hash: str
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class AuditChainVerifyResponse(BaseModel):
    intact: bool
    checked_count: int
    first_broken_id: int | None = None
    historical_fork_count: int = 0
    historical_fork_ids: list[int] = []
    hash_corruption_count: int = 0
    last_fork_audit_id: int | None = None
    recent_chain_intact_since_last_fork: bool = True
    recent_verified_count: int = 0
