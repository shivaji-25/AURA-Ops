from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import httpx

from ..normalization import NormalizedSignal, normalize_trace_summary
from .http_base import AdapterQueryError, HttpTelemetryClient

ALLOWED_TRACE_SERVICES = frozenset(
    {
        "api-gateway",
        "auth-service",
        "catalog-service",
        "booking-service",
        "payment-service",
        "notification-service",
        "admin-service",
    }
)
_TRACE_ID_RE = re.compile(r"^[0-9a-f]{16,32}$")


@dataclass
class SpanSummary:
    span_id: str
    parent_span_id: str | None
    service_name: str
    operation_name: str
    duration_ms: float | None
    is_error: bool
    start_ms: float | None = None
    end_ms: float | None = None


@dataclass
class ParsedTrace:
    trace_id: str
    root_service: str
    root_operation: str
    duration_ms: float | None
    participating_services: list[str]
    spans: list[SpanSummary]
    error_span_count: int
    start_time_unix_nano: int | None
    signal: NormalizedSignal


class TempoAdapter:
    """Direct Grafana Tempo HTTP API adapter (never queries OTel Collector for storage)."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_sec: float = 5.0,
        max_retries: int = 1,
        max_limit: int = 20,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = HttpTelemetryClient(
            base_url, timeout_sec=timeout_sec, max_retries=max_retries, transport=transport
        )
        self.max_limit = max_limit

    def close(self) -> None:
        self._client.close()

    def health_check(self) -> bool:
        # Tempo 2.6 single-binary /ready can briefly return 503 while ingester waits 15s;
        # fall back to checking /api/search?limit=1 directly so real query availability is reported accurately.
        if self._client.check_get_ok("/ready"):
            return True
        return self._client.check_get_ok("/api/search", params={"limit": 1})

    def search_traces(
        self,
        *,
        service: str | None = None,
        limit: int = 10,
        exclude_actuator: bool = True,
    ) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, self.max_limit))
        params: dict[str, Any] = {"limit": bounded_limit}
        clauses: list[str] = []
        if service is not None:
            if service not in ALLOWED_TRACE_SERVICES:
                raise AdapterQueryError(f"Service '{service}' is not an allowed Tempo trace service.")
            clauses.append(f'resource.service.name="{service}"')
        if exclude_actuator:
            clauses.append('name !~ ".*actuator.*"')
        if clauses:
            params["q"] = "{ " + " && ".join(clauses) + " }"
        payload = self._client.get_json("/api/search", params=params)
        return list(payload.get("traces", []))

    def get_trace(self, trace_id: str, *, max_spans: int = 100) -> ParsedTrace:
        if not _TRACE_ID_RE.match(trace_id):
            raise AdapterQueryError("trace_id must be a lowercase hexadecimal string (16-32 chars).")
        payload = self._client.get_json(f"/api/traces/{trace_id}")
        return self._parse_otlp_trace(trace_id, payload, max_spans=max_spans)

    @staticmethod
    def _parse_otlp_trace(trace_id: str, payload: dict[str, Any], *, max_spans: int = 100) -> ParsedTrace:
        spans: list[SpanSummary] = []
        services: set[str] = set()
        root_service = "unknown"
        root_operation = "unknown"
        min_start_ns: int | None = None
        max_end_ns: int | None = None
        error_span_count = 0

        for batch in payload.get("batches", []):
            svc_name = "unknown"
            for attr in batch.get("resource", {}).get("attributes", []):
                if attr.get("key") == "service.name":
                    svc_name = str(attr.get("value", {}).get("stringValue", "unknown"))
                    break
            services.add(svc_name)

            for scope_span in batch.get("scopeSpans", []):
                for sp in scope_span.get("spans", []):
                    parent_id = sp.get("parentSpanId") or None
                    start_ns = int(sp["startTimeUnixNano"]) if "startTimeUnixNano" in sp else None
                    end_ns = int(sp["endTimeUnixNano"]) if "endTimeUnixNano" in sp else None
                    dur_ms: float | None = None
                    if start_ns is not None and end_ns is not None and end_ns >= start_ns:
                        dur_ms = round((end_ns - start_ns) / 1e6, 3)
                        min_start_ns = start_ns if min_start_ns is None else min(min_start_ns, start_ns)
                        max_end_ns = end_ns if max_end_ns is None else max(max_end_ns, end_ns)

                    status_code = sp.get("status", {}).get("code")
                    is_err = status_code in (2, "STATUS_CODE_ERROR")
                    if is_err:
                        error_span_count += 1

                    op_name = str(sp.get("name", "unknown"))
                    if parent_id is None and root_service == "unknown":
                        root_service = svc_name
                        root_operation = op_name

                    if len(spans) < max_spans:
                        spans.append(
                            SpanSummary(
                                span_id=str(sp.get("spanId", "")),
                                parent_span_id=str(parent_id) if parent_id else None,
                                service_name=svc_name,
                                operation_name=op_name,
                                duration_ms=dur_ms,
                                is_error=is_err,
                                start_ms=round(start_ns / 1e6, 3) if start_ns is not None else None,
                                end_ms=round(end_ns / 1e6, 3) if end_ns is not None else None,
                            )
                        )

        total_dur_ms: float | None = None
        if min_start_ns is not None and max_end_ns is not None and max_end_ns >= min_start_ns:
            total_dur_ms = round((max_end_ns - min_start_ns) / 1e6, 3)

        if root_service == "unknown" and services:
            root_service = sorted(services)[0]

        signal = normalize_trace_summary(
            service_name=root_service,
            trace_id=trace_id,
            root_operation=root_operation,
            duration_ms=total_dur_ms,
            participating_services=sorted(services),
            span_count=len(spans),
            error_span_count=error_span_count,
            observed_at=(min_start_ns / 1e9) if min_start_ns is not None else None,
            external_ref=f"tempo://traces/{trace_id}",
        )
        return ParsedTrace(
            trace_id=trace_id,
            root_service=root_service,
            root_operation=root_operation,
            duration_ms=total_dur_ms,
            participating_services=sorted(services),
            spans=spans,
            error_span_count=error_span_count,
            start_time_unix_nano=min_start_ns,
            signal=signal,
        )
