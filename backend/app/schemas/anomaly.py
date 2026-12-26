from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import ensure_utc_iso


class AnomalyDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    anomaly_id: int
    service_id: int
    service_name: str | None = None
    incident_id: int | None
    evidence_id: int | None
    signal_type: str
    metric_or_event_key: str
    detector_name: str
    detector_version: str
    observed_value: Decimal | None
    baseline_value: Decimal | None
    expected_range: str | None
    anomaly_score: Decimal | None
    configured_threshold: Decimal | None
    severity: str
    observation_window: str
    status: str
    data_quality_status: str
    explanation: str
    external_ref: str | None
    dedup_key: str
    detected_at: datetime
    created_at: datetime

    @field_validator("detected_at", "created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class AnomalySummaryDto(BaseModel):
    total: int
    by_severity: dict[str, int]
    by_detector: dict[str, int]
    by_status: dict[str, int]


class DetectionRunRequest(BaseModel):
    service_names: list[str] | None = None
    window_minutes: int = Field(default=30, ge=5, le=120)
    step_sec: int = Field(default=15, ge=5, le=300)


class DetectionTrainRequest(BaseModel):
    service_names: list[str] | None = None
    window_minutes: int = Field(default=60, ge=15, le=240)
    step_sec: int = Field(default=15, ge=5, le=300)


class DetectionRunResponse(BaseModel):
    evaluated_services: int
    total_checks: int
    anomalies_flagged: int
    anomalies_persisted: int
    incidents_created: int
    unavailable_or_missing_checks: int
    disagreements: list[dict[str, Any]]
    ran_at: datetime
