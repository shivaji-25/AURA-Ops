from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import ensure_utc_iso

EvidenceSourceType = Literal["METRIC", "LOG", "TRACE", "DEPENDENCY", "INVARIANT", "PROBE", "CONFIG"]
EvidenceStance = Literal["SUPPORTING", "CONTRADICTING", "MISSING", "NEUTRAL"]
ExternalSystem = Literal["PROMETHEUS", "LOKI", "TEMPO", "MYSQL_RO", "HTTP_PROBE", "INTERNAL"]
DataQuality = Literal["VALID", "MISSING", "UNAVAILABLE", "STALE", "INVALID", "DUPLICATE"]


class EvidenceCreateRequest(BaseModel):
    incident_id: int | None = None
    service_name: str | None = None
    source_type: EvidenceSourceType
    stance: EvidenceStance = "SUPPORTING"
    external_system: ExternalSystem
    external_ref: str | None = Field(default=None, max_length=512)
    summary: str = Field(..., min_length=1, max_length=1000)
    metric_name: str | None = Field(default=None, max_length=128)
    metric_value: Decimal | None = None
    unit: str | None = Field(default=None, max_length=32)
    severity: str | None = Field(default=None, max_length=16)
    trace_id: str | None = Field(default=None, max_length=64)
    span_id: str | None = Field(default=None, max_length=32)
    correlation_id: str | None = Field(default=None, max_length=64)
    data_quality_status: DataQuality = "VALID"
    is_available: bool = True
    observed_at: datetime | None = None


class EvidenceDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    evidence_id: int
    incident_id: int | None
    service_id: int | None
    service_name: str | None = None
    candidate_id: int | None
    source_type: str
    stance: str
    external_system: str
    external_ref: str | None
    payload_hash: str
    summary_redacted: str
    metric_name: str | None
    metric_value: Decimal | None
    unit: str | None
    severity: str | None
    trace_id: str | None
    span_id: str | None
    correlation_id: str | None
    data_quality_status: str
    is_available: bool
    observed_at: datetime
    collected_at: datetime
    created_at: datetime

    @field_validator("observed_at", "collected_at", "created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)
