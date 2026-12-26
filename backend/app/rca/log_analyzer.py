from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from ..adapters import AdapterQueryError, AdapterUnavailableError, LokiAdapter

LOG_MATCH_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("LOG_RULE_CONN_TIMEOUT", "CONNECTION_TIMEOUT", re.compile(r"(?i)(timeout|timed out|SocketTimeoutException|ReadTimeout)")),
    ("LOG_RULE_DB_EXC", "DB_EXCEPTION", re.compile(r"(?i)(SQLException|JDBCConnectionException|HikariPool|Communications link failure|DataAccessException)")),
    ("LOG_RULE_DEP_FAIL", "DEPENDENCY_FAILURE", re.compile(r"(?i)(Connection refused|ConnectException|RestClientException|WebClientRequestException|502|503|504)")),
    ("LOG_RULE_RESOURCE", "RESOURCE_EXHAUSTION", re.compile(r"(?i)(OutOfMemoryError|unable to create native thread|pool.*exhausted|disk full)")),
    ("LOG_RULE_HTTP_ERR", "HTTP_ERROR", re.compile(r"(?i)(HTTP\s+5\d\d|Internal Server Error|Unauthorized|401|403)")),
    ("LOG_RULE_APP_EXC", "APP_EXCEPTION", re.compile(r"(?i)(Exception:|NullPointerException|IllegalStateException|ERROR)")),
]


@dataclass(frozen=True)
class LogEvidenceItem:
    service_name: str
    category: str
    rule_id: str
    severity: str | None
    trace_id: str | None
    occurrence_count: int
    sample_redacted: str
    external_ref: str
    observed_at: datetime


class LogEvidenceAnalyzer:
    """Deterministic log analyzer with stack-trace deduplication (zero LLM/external AI API)."""

    def __init__(self, loki: LokiAdapter) -> None:
        self.loki = loki

    def analyze_services(
        self,
        services: list[str],
        *,
        start_utc: datetime,
        end_utc: datetime,
        limit_per_service: int = 50,
    ) -> tuple[list[LogEvidenceItem], list[str]]:
        grouped: dict[tuple[str, str, str], LogEvidenceItem] = {}
        unavailable: list[str] = []

        for svc in sorted(set(services)):
            try:
                signals = self.loki.query_logs(
                    service=svc,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    limit=limit_per_service,
                )
            except (AdapterUnavailableError, AdapterQueryError):
                unavailable.append(svc)
                continue

            for sig in signals:
                msg = sig.summary_redacted
                for rule_id, category, pattern in LOG_MATCH_RULES:
                    if pattern.search(msg):
                        sig_key = (svc, category, re.sub(r"\d+", "#", msg[:80]))
                        existing = grouped.get(sig_key)
                        if existing is not None:
                            grouped[sig_key] = LogEvidenceItem(
                                service_name=existing.service_name,
                                category=existing.category,
                                rule_id=existing.rule_id,
                                severity=existing.severity or sig.severity,
                                trace_id=existing.trace_id or sig.trace_id,
                                occurrence_count=existing.occurrence_count + 1,
                                sample_redacted=existing.sample_redacted,
                                external_ref=existing.external_ref,
                                observed_at=max(existing.observed_at, sig.observed_at),
                            )
                        else:
                            grouped[sig_key] = LogEvidenceItem(
                                service_name=svc,
                                category=category,
                                rule_id=rule_id,
                                severity=sig.severity,
                                trace_id=sig.trace_id,
                                occurrence_count=1,
                                sample_redacted=msg[:300],
                                external_ref=sig.external_ref,
                                observed_at=sig.observed_at,
                            )
                        break  # Count each log line under its highest-priority matching rule only

        return list(grouped.values()), unavailable
