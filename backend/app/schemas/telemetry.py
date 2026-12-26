from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ..normalization import NormalizedSignal


class TelemetryStatusResponse(BaseModel):
    prometheus: str
    loki: str
    tempo: str
    checked_at: datetime


class MetricsQueryResponse(BaseModel):
    service: str
    metric_key: str
    source_available: bool
    signals: list[NormalizedSignal]


class LogsQueryResponse(BaseModel):
    service: str | None
    severity: str | None
    trace_id: str | None
    source_available: bool
    signals: list[NormalizedSignal]


class SpanDto(BaseModel):
    span_id: str
    parent_span_id: str | None
    service_name: str
    operation_name: str
    duration_ms: float | None
    is_error: bool


class TraceDetailDto(BaseModel):
    trace_id: str
    root_service: str
    root_operation: str
    duration_ms: float | None
    participating_services: list[str]
    span_count: int
    error_span_count: int
    spans: list[SpanDto]
    signal: NormalizedSignal


class TracesQueryResponse(BaseModel):
    source_available: bool
    traces: list[dict[str, Any]] = Field(default_factory=list)
    trace_detail: TraceDetailDto | None = None
