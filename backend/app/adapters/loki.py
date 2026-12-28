from __future__ import annotations

import re
from datetime import datetime

import httpx

from ..normalization import NormalizedSignal, normalize_log_entry
from .http_base import AdapterQueryError, HttpTelemetryClient

ALLOWED_LOKI_SERVICES = frozenset(
    {
        "api-gateway",
        "auth-service",
        "catalog-service",
        "booking-service",
        "payment-service",
        "notification-service",
        "admin-service",
        "frontend",
        "mysql-db",
    }
)
ALLOWED_SEVERITIES = frozenset({"TRACE", "DEBUG", "INFO", "WARN", "ERROR"})
_TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_INLINE_TRACE_RE = re.compile(r"trace_id=([0-9a-f]{32})")
_INLINE_SPAN_RE = re.compile(r"span_id=([0-9a-f]{16})")


class LokiAdapter:
    """Read-only Loki LogQL adapter with bounded selectors and defense-in-depth redaction."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_sec: float = 5.0,
        max_retries: int = 1,
        max_limit: int = 100,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = HttpTelemetryClient(
            base_url, timeout_sec=timeout_sec, max_retries=max_retries, transport=transport
        )
        self.max_limit = max_limit

    def close(self) -> None:
        self._client.close()

    def health_check(self) -> bool:
        return self._client.check_get_ok("/ready")

    def query_logs(
        self,
        *,
        service: str | None = None,
        severity: str | None = None,
        trace_id: str | None = None,
        start_utc: datetime,
        end_utc: datetime,
        limit: int = 50,
    ) -> list[NormalizedSignal]:
        if end_utc <= start_utc:
            raise AdapterQueryError("end_utc must be after start_utc.")

        selectors: list[str] = []
        if service is not None:
            if service not in ALLOWED_LOKI_SERVICES:
                raise AdapterQueryError(f"Service '{service}' is not an allowed Loki service label.")
            selectors.append(f'service="{service}"')
        else:
            selectors.append('container=~"cinebook-.*"')

        if severity is not None:
            sev_upper = severity.upper()
            if sev_upper not in ALLOWED_SEVERITIES:
                raise AdapterQueryError(f"Severity '{severity}' is not supported.")
            selectors.append(f'level="{sev_upper}"')

        logql = "{" + ", ".join(selectors) + "}"
        if trace_id is not None:
            if not _TRACE_ID_RE.match(trace_id):
                raise AdapterQueryError("trace_id must be a 32-character lowercase hex string.")
            logql += f' |= "trace_id={trace_id}"'

        bounded_limit = max(1, min(limit, self.max_limit))
        payload = self._client.get_json(
            "/loki/api/v1/query_range",
            params={
                "query": logql,
                "start": int(start_utc.timestamp() * 1e9),
                "end": int(end_utc.timestamp() * 1e9),
                "limit": bounded_limit,
                "direction": "backward",
            },
        )
        if payload.get("status") != "success":
            raise AdapterQueryError("Loki query failed.")

        signals: list[NormalizedSignal] = []
        for stream in payload.get("data", {}).get("result", []):
            labels = stream.get("stream", {})
            svc_name = str(labels.get("service") or labels.get("container", "unknown").removeprefix("cinebook-"))
            lvl = labels.get("level") or labels.get("detected_level")
            meta_trace = labels.get("trace_id")
            meta_span = labels.get("span_id")

            for ts_ns, line in stream.get("values", []):
                found_trace = meta_trace
                found_span = meta_span
                if not found_trace:
                    m_t = _INLINE_TRACE_RE.search(line)
                    if m_t:
                        found_trace = m_t.group(1)
                if not found_span:
                    m_s = _INLINE_SPAN_RE.search(line)
                    if m_s:
                        found_span = m_s.group(1)

                signals.append(
                    normalize_log_entry(
                        service_name=svc_name,
                        message=line,
                        timestamp_ns=ts_ns,
                        severity=lvl,
                        trace_id=found_trace,
                        span_id=found_span,
                        external_ref=f"loki://query_range?service={svc_name}&ts={ts_ns}",
                    )
                )
        return signals
