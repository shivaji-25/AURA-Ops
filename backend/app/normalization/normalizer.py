from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..core.redaction import redact_text

TelemetryType = Literal["METRIC", "LOG", "TRACE"]
ExternalSource = Literal["PROMETHEUS", "LOKI", "TEMPO"]
DataQualityStatus = Literal["VALID", "MISSING", "UNAVAILABLE", "STALE", "INVALID", "DUPLICATE"]


class NormalizedSignal(BaseModel):
    """Common internal telemetry representation across metrics, logs, and traces."""

    service_name: str
    telemetry_type: TelemetryType
    source: ExternalSource
    observed_at: datetime
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metric_name: str | None = None
    metric_value: Decimal | None = None
    unit: str | None = None
    severity: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    correlation_id: str | None = None
    external_ref: str
    summary_redacted: str
    payload_hash: str
    data_quality_status: DataQualityStatus = "VALID"
    is_available: bool = True


def to_utc(dt: datetime | float | int | str | None) -> datetime:
    """Normalize timestamps (epoch seconds, ISO-8601, naive UTC) into aware UTC datetime."""
    if dt is None:
        return datetime.now(timezone.utc)
    if isinstance(dt, (int, float)):
        return datetime.fromtimestamp(float(dt), tz=timezone.utc)
    if isinstance(dt, str):
        cleaned = dt.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(cleaned)
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_payload_hash(components: dict[str, Any]) -> str:
    """Stable SHA-256 hash used for evidence deduplication and provenance."""
    canonical = json.dumps(components, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_numeric_value(raw: Any) -> tuple[Decimal | None, DataQualityStatus]:
    """Parse numeric telemetry value without EVER turning missing/NaN/Inf into zero."""
    if raw is None or raw == "":
        return None, "MISSING"
    try:
        flt = float(raw)
    except (TypeError, ValueError):
        return None, "INVALID"
    if math.isnan(flt) or math.isinf(flt):
        return None, "MISSING"
    try:
        return Decimal(str(round(flt, 6))), "VALID"
    except InvalidOperation:
        return None, "INVALID"


def normalize_metric_sample(
    *,
    service_name: str,
    metric_name: str,
    unit: str,
    raw_value: Any,
    observed_at: datetime | float | int | str | None,
    external_ref: str,
    source_available: bool = True,
) -> NormalizedSignal:
    ts = to_utc(observed_at)
    if not source_available:
        summary = redact_text(f"{service_name} {metric_name}: source unavailable")
        p_hash = compute_payload_hash(
            {"src": "PROMETHEUS", "svc": service_name, "m": metric_name, "t": ts.isoformat(), "st": "UNAVAILABLE"}
        )
        return NormalizedSignal(
            service_name=service_name,
            telemetry_type="METRIC",
            source="PROMETHEUS",
            observed_at=ts,
            metric_name=metric_name,
            metric_value=None,
            unit=unit,
            external_ref=external_ref,
            summary_redacted=summary,
            payload_hash=p_hash,
            data_quality_status="UNAVAILABLE",
            is_available=False,
        )

    val, quality = parse_numeric_value(raw_value)
    is_avail = quality == "VALID"
    summary = (
        redact_text(f"{service_name} {metric_name}={val} {unit}")
        if is_avail
        else redact_text(f"{service_name} {metric_name}: {quality.lower()} observation")
    )
    p_hash = compute_payload_hash(
        {
            "src": "PROMETHEUS",
            "svc": service_name,
            "m": metric_name,
            "v": str(val) if val is not None else None,
            "t": ts.isoformat(),
            "q": quality,
        }
    )
    return NormalizedSignal(
        service_name=service_name,
        telemetry_type="METRIC",
        source="PROMETHEUS",
        observed_at=ts,
        metric_name=metric_name,
        metric_value=val,
        unit=unit,
        external_ref=external_ref,
        summary_redacted=summary,
        payload_hash=p_hash,
        data_quality_status=quality,
        is_available=is_avail,
    )


def normalize_log_entry(
    *,
    service_name: str,
    message: str,
    timestamp_ns: str | int,
    severity: str | None = None,
    trace_id: str | None = None,
    span_id: str | None = None,
    external_ref: str,
) -> NormalizedSignal:
    ts = to_utc(int(timestamp_ns) / 1e9)
    sanitized_msg = redact_text(message, max_length=500)
    sev = severity.upper() if severity else None
    p_hash = compute_payload_hash(
        {
            "src": "LOKI",
            "svc": service_name,
            "t": str(timestamp_ns),
            "msg": sanitized_msg,
            "trace_id": trace_id,
        }
    )
    return NormalizedSignal(
        service_name=service_name,
        telemetry_type="LOG",
        source="LOKI",
        observed_at=ts,
        severity=sev,
        trace_id=trace_id,
        span_id=span_id,
        correlation_id=trace_id,
        external_ref=external_ref,
        summary_redacted=sanitized_msg,
        payload_hash=p_hash,
        data_quality_status="VALID",
        is_available=True,
    )


def normalize_trace_summary(
    *,
    service_name: str,
    trace_id: str,
    root_operation: str,
    duration_ms: float | int | None,
    participating_services: list[str],
    span_count: int,
    error_span_count: int,
    observed_at: datetime | float | int | str | None,
    external_ref: str,
) -> NormalizedSignal:
    ts = to_utc(observed_at)
    val, quality = parse_numeric_value(duration_ms)
    sev = "ERROR" if error_span_count > 0 else "INFO"
    summary = redact_text(
        f"Trace {trace_id} ({root_operation}) dur={val}ms spans={span_count} errors={error_span_count} "
        f"services={','.join(sorted(participating_services))}",
        max_length=500,
    )
    p_hash = compute_payload_hash(
        {"src": "TEMPO", "trace_id": trace_id, "spans": span_count, "errors": error_span_count}
    )
    return NormalizedSignal(
        service_name=service_name,
        telemetry_type="TRACE",
        source="TEMPO",
        observed_at=ts,
        metric_name="trace_duration_ms",
        metric_value=val,
        unit="ms",
        severity=sev,
        trace_id=trace_id,
        correlation_id=trace_id,
        external_ref=external_ref,
        summary_redacted=summary,
        payload_hash=p_hash,
        data_quality_status=quality,
        is_available=quality == "VALID",
    )


def deduplicate_signals(signals: list[NormalizedSignal]) -> list[NormalizedSignal]:
    seen: set[str] = set()
    unique: list[NormalizedSignal] = []
    for sig in signals:
        if sig.payload_hash in seen:
            continue
        seen.add(sig.payload_hash)
        unique.append(sig)
    return unique
