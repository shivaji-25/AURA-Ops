from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import ensure_utc_iso

IncidentSeverity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
IncidentStatus = Literal[
    "OPEN",
    "INVESTIGATING",
    "AWAITING_APPROVAL",
    "REMEDIATING",
    "VERIFYING",
    "RESOLVED",
    "ESCALATED",
    "CLOSED",
]
IncidentSource = Literal["MANUAL_TEST", "MANUAL_OPERATOR", "AUTO_DETECTED"]


class IncidentCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    severity: IncidentSeverity = "MEDIUM"
    primary_service_id: int | None = None
    source: Literal["MANUAL_TEST", "MANUAL_OPERATOR"] = "MANUAL_TEST"
    is_baseline_known: bool = False
    run_id: str | None = Field(default=None, max_length=64)


class IncidentUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None
    rationale: str | None = Field(default=None, max_length=500)


class IncidentStatusUpdateRequest(BaseModel):
    target_status: IncidentStatus
    rationale: str = Field(..., min_length=3, max_length=500)


class IncidentDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    incident_id: int
    incident_key: str
    title: str
    description: str | None
    severity: str
    status: str
    source: str
    primary_service_id: int | None
    correlation_window_key: str | None
    current_entropy: Decimal | None
    top_confidence: Decimal | None
    is_baseline_known: bool
    run_id: str | None
    created_by: str
    started_at: datetime
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("started_at", "resolved_at", "created_at", "updated_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)
