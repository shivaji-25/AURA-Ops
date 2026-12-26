from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..adapters import AdapterQueryError, AdapterUnavailableError, ParsedTrace, SpanSummary, TempoAdapter


@dataclass(frozen=True)
class TraceEvidenceItem:
    trace_id: str
    root_service: str
    root_operation: str
    participating_services: list[str]
    total_duration_ms: float | None
    error_span_count: int
    slowest_downstream_service: str | None
    slowest_db_span_ms: float | None
    local_self_ms_by_service: dict[str, float]
    edges_observed: list[tuple[str, str]]
    external_ref: str


def _is_actuator_noise(operation_name: str) -> bool:
    op = operation_name.lower()
    return "/actuator/" in op or "actuator" in op


def merge_intervals(intervals: list[tuple[float, float]]) -> float:
    """Merge overlapping/parallel intervals to avoid double-counting nested or concurrent spans."""
    if not intervals:
        return 0.0
    ordered = sorted(intervals)
    cur_start, cur_end = ordered[0]
    total = 0.0
    for s, e in ordered[1:]:
        if s <= cur_end:
            cur_end = max(cur_end, e)
        else:
            total += max(0.0, cur_end - cur_start)
            cur_start, cur_end = s, e
    total += max(0.0, cur_end - cur_start)
    return total


def analyze_parsed_trace(parsed: ParsedTrace) -> TraceEvidenceItem | None:
    """Analyze a single ParsedTrace, skipping Actuator scrapes and double-counting."""
    if _is_actuator_noise(parsed.root_operation):
        return None

    by_id: dict[str, SpanSummary] = {s.span_id: s for s in parsed.spans if s.span_id}
    edges: set[tuple[str, str]] = set()
    child_wait_intervals_by_svc: dict[str, list[tuple[float, float]]] = {}
    child_wait_fallback_by_svc: dict[str, float] = {}
    gross_by_svc: dict[str, float] = {}
    slowest_db_ms: float | None = None
    slowest_downstream: str | None = None
    slowest_downstream_ms = -1.0

    for sp in parsed.spans:
        dur = sp.duration_ms or 0.0
        gross_by_svc[sp.service_name] = max(gross_by_svc.get(sp.service_name, 0.0), dur)
        op_up = sp.operation_name.upper()
        if any(k in op_up for k in ("SELECT ", "INSERT ", "UPDATE ", "DELETE ")):
            slowest_db_ms = dur if slowest_db_ms is None else max(slowest_db_ms, dur)

        if sp.parent_span_id and sp.parent_span_id in by_id:
            parent = by_id[sp.parent_span_id]
            if parent.service_name != sp.service_name:
                edges.add((parent.service_name, sp.service_name))
                if sp.start_ms is not None and sp.end_ms is not None and sp.end_ms >= sp.start_ms:
                    child_wait_intervals_by_svc.setdefault(parent.service_name, []).append((sp.start_ms, sp.end_ms))
                else:
                    child_wait_fallback_by_svc[parent.service_name] = child_wait_fallback_by_svc.get(parent.service_name, 0.0) + dur
                if dur > slowest_downstream_ms:
                    slowest_downstream_ms = dur
                    slowest_downstream = sp.service_name

    # Merge parallel/overlapping child span intervals so concurrent fan-out does NOT inflate wait time
    self_time: dict[str, float] = {}
    for svc, gross in gross_by_svc.items():
        merged_wait = merge_intervals(child_wait_intervals_by_svc.get(svc, []))
        wait_total = merged_wait + child_wait_fallback_by_svc.get(svc, 0.0)
        self_time[svc] = round(max(0.0, gross - wait_total), 3)

    return TraceEvidenceItem(
        trace_id=parsed.trace_id,
        root_service=parsed.root_service,
        root_operation=parsed.root_operation,
        participating_services=parsed.participating_services,
        total_duration_ms=parsed.duration_ms,
        error_span_count=parsed.error_span_count,
        slowest_downstream_service=slowest_downstream,
        slowest_db_span_ms=slowest_db_ms,
        local_self_ms_by_service=self_time,
        edges_observed=sorted(edges),
        external_ref=f"tempo://traces/{parsed.trace_id}",
    )


class TraceEvidenceAnalyzer:
    """Queries Tempo directly and extracts business request chains (filters Actuator noise)."""

    def __init__(self, tempo: TempoAdapter) -> None:
        self.tempo = tempo

    def analyze_services(
        self,
        services: list[str],
        *,
        max_traces_per_service: int = 5,
    ) -> tuple[list[TraceEvidenceItem], bool]:
        items: list[TraceEvidenceItem] = []
        seen_ids: set[str] = set()
        available = True

        for svc in sorted(set(services)):
            try:
                summaries = self.tempo.search_traces(service=svc, limit=max_traces_per_service * 3)
            except AdapterUnavailableError:
                available = False
                break
            except AdapterQueryError:
                continue

            taken = 0
            for summary in summaries:
                if taken >= max_traces_per_service:
                    break
                op_name = str(summary.get("rootTraceName", ""))
                if _is_actuator_noise(op_name):
                    continue
                tid = str(summary.get("traceID", ""))
                if not tid or tid in seen_ids:
                    continue
                seen_ids.add(tid)
                try:
                    parsed = self.tempo.get_trace(tid)
                except (AdapterUnavailableError, AdapterQueryError):
                    continue
                item = analyze_parsed_trace(parsed)
                if item is not None:
                    items.append(item)
                    taken += 1

        return items, available
