from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..adapters import (
    AdapterQueryError,
    AdapterUnavailableError,
    LokiAdapter,
    PrometheusAdapter,
    TempoAdapter,
)
from ..core.errors import AuraAppError
from ..normalization import normalize_metric_sample
from ..schemas.telemetry import (
    LogsQueryResponse,
    MetricsQueryResponse,
    SpanDto,
    TelemetryStatusResponse,
    TraceDetailDto,
    TracesQueryResponse,
)


class TelemetryService:
    """Facade orchestrating independent Prometheus, Loki, and Tempo adapters."""

    def __init__(
        self,
        *,
        prometheus: PrometheusAdapter,
        loki: LokiAdapter,
        tempo: TempoAdapter,
    ) -> None:
        self.prometheus = prometheus
        self.loki = loki
        self.tempo = tempo

    def get_status(self) -> TelemetryStatusResponse:
        return TelemetryStatusResponse(
            prometheus="UP" if self.prometheus.health_check() else "DOWN",
            loki="UP" if self.loki.health_check() else "DOWN",
            tempo="UP" if self.tempo.health_check() else "DOWN",
            checked_at=datetime.now(timezone.utc),
        )

    def query_metrics(
        self,
        *,
        service: str,
        metric_key: str,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        step_sec: int = 15,
    ) -> MetricsQueryResponse:
        try:
            if start_utc is not None and end_utc is not None:
                signals = self.prometheus.query_range(
                    service, metric_key, start_utc=start_utc, end_utc=end_utc, step_sec=step_sec
                )
            else:
                signals = [self.prometheus.query_instant(service, metric_key)]
            return MetricsQueryResponse(
                service=service,
                metric_key=metric_key,
                source_available=True,
                signals=signals,
            )
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            unavailable = normalize_metric_sample(
                service_name=service,
                metric_name=metric_key,
                unit="unknown",
                raw_value=None,
                observed_at=datetime.now(timezone.utc),
                external_ref=f"prometheus://query?template={metric_key}&service={service}",
                source_available=False,
            )
            return MetricsQueryResponse(
                service=service,
                metric_key=metric_key,
                source_available=False,
                signals=[unavailable],
            )

    def query_logs(
        self,
        *,
        service: str | None = None,
        severity: str | None = None,
        trace_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        limit: int = 50,
    ) -> LogsQueryResponse:
        end = end_utc or datetime.now(timezone.utc)
        start = start_utc or (end - timedelta(minutes=30))
        try:
            signals = self.loki.query_logs(
                service=service,
                severity=severity,
                trace_id=trace_id,
                start_utc=start,
                end_utc=end,
                limit=limit,
            )
            return LogsQueryResponse(
                service=service,
                severity=severity,
                trace_id=trace_id,
                source_available=True,
                signals=signals,
            )
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            return LogsQueryResponse(
                service=service,
                severity=severity,
                trace_id=trace_id,
                source_available=False,
                signals=[],
            )

    def query_traces(
        self,
        *,
        service: str | None = None,
        trace_id: str | None = None,
        limit: int = 10,
    ) -> TracesQueryResponse:
        try:
            if trace_id is not None:
                parsed = self.tempo.get_trace(trace_id)
                detail = TraceDetailDto(
                    trace_id=parsed.trace_id,
                    root_service=parsed.root_service,
                    root_operation=parsed.root_operation,
                    duration_ms=parsed.duration_ms,
                    participating_services=parsed.participating_services,
                    span_count=len(parsed.spans),
                    error_span_count=parsed.error_span_count,
                    spans=[
                        SpanDto(
                            span_id=s.span_id,
                            parent_span_id=s.parent_span_id,
                            service_name=s.service_name,
                            operation_name=s.operation_name,
                            duration_ms=s.duration_ms,
                            is_error=s.is_error,
                        )
                        for s in parsed.spans
                    ],
                    signal=parsed.signal,
                )
                return TracesQueryResponse(source_available=True, trace_detail=detail)
            summaries = self.tempo.search_traces(service=service, limit=limit)
            return TracesQueryResponse(source_available=True, traces=summaries)
        except AdapterQueryError as exc:
            raise AuraAppError("INVALID_TELEMETRY_QUERY", str(exc), status_code=400) from exc
        except AdapterUnavailableError:
            return TracesQueryResponse(source_available=False, traces=[])
