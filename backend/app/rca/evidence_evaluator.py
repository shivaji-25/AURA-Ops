from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..detection import QualityStatus
from ..invariants.rca_integration import map_evaluation_rows_to_rca_evidence
from .candidate_generator import CandidateHypothesis
from .incident_analyzer import IncidentContext
from .log_analyzer import LogEvidenceItem
from .metric_analyzer import MetricEvidenceItem
from .trace_analyzer import TraceEvidenceItem


@dataclass(frozen=True)
class ClassifiedEvidence:
    candidate_code: str
    evidence_type: str  # "METRIC" | "LOG" | "TRACE" | "ANOMALY" | "INVARIANT"
    source_service: str
    classification: str  # "SUPPORTING" | "CONTRADICTING" | "MISSING" | "NEUTRAL"
    rule_id: str
    data_quality: str
    temporal_relevance: float
    explanation: str
    external_ref: str | None = None
    observed_at: datetime | None = None
    is_symptom_only: bool = False


@dataclass
class CandidateEvidenceBundle:
    candidate: CandidateHypothesis
    supporting: list[ClassifiedEvidence] = field(default_factory=list)
    contradicting: list[ClassifiedEvidence] = field(default_factory=list)
    missing: list[ClassifiedEvidence] = field(default_factory=list)
    neutral: list[ClassifiedEvidence] = field(default_factory=list)
    evidence_coverage: float = 0.0
    unresolved_questions: list[str] = field(default_factory=list)


class EvidenceEvaluator:
    """Classifies metric, log, trace, and anomaly observations per candidate hypothesis.

    Missing evidence is NEVER treated as contradicting evidence.
    """

    def evaluate(
        self,
        *,
        context: IncidentContext,
        candidates: list[CandidateHypothesis],
        metrics: list[MetricEvidenceItem],
        logs: list[LogEvidenceItem],
        traces: list[TraceEvidenceItem],
        loki_unavailable_services: list[str],
        tempo_available: bool,
    ) -> list[CandidateEvidenceBundle]:
        bundles: list[CandidateEvidenceBundle] = []

        for cand in candidates:
            bundle = CandidateEvidenceBundle(candidate=cand)
            if cand.cause_category == "UNKNOWN_CAUSE":
                bundles.append(bundle)
                continue

            seen_keys: set[tuple[str, str, str]] = set()
            available_types: set[str] = set()

            def _add(item: ClassifiedEvidence) -> None:
                key = (item.evidence_type, item.source_service, item.rule_id)
                if key in seen_keys:
                    return
                seen_keys.add(key)
                if item.classification == "SUPPORTING":
                    bundle.supporting.append(item)
                    available_types.add(item.evidence_type)
                elif item.classification == "CONTRADICTING":
                    bundle.contradicting.append(item)
                    available_types.add(item.evidence_type)
                elif item.classification == "MISSING":
                    bundle.missing.append(item)
                else:
                    bundle.neutral.append(item)
                    available_types.add(item.evidence_type)

            # 1. Existing anomaly signals on the candidate service
            for a in context.anomalies:
                if a["service_name"] != cand.service_name:
                    continue
                mk = str(a["metric_or_event_key"]).lower()
                matched = (
                    (cand.cause_category == "CPU_SATURATION" and "cpu" in mk)
                    or (cand.cause_category == "MEMORY_PRESSURE" and "heap" in mk)
                    or (cand.cause_category == "DB_POOL_EXHAUSTION" and ("hikari" in mk or "db_pool" in mk))
                    or (cand.cause_category == "EXCESSIVE_LOAD" and ("request_rate" in mk or "thread" in mk))
                    or (cand.cause_category == "DOWNSTREAM_LATENCY" and "latency" in mk)
                    or (cand.cause_category == "SERVICE_UNAVAILABLE" and ("service_up" in mk or "unavailable" in mk or "health" in mk))
                )
                if matched:
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="ANOMALY",
                            source_service=cand.service_name,
                            classification="SUPPORTING",
                            rule_id=f"ANOMALY_{a['detector_name']}",
                            data_quality=a["data_quality_status"],
                            temporal_relevance=1.0,
                            explanation=f"{a['detector_name']} flagged {a['metric_or_event_key']} (score={a['anomaly_score']}).",
                            observed_at=a["detected_at"],
                        )
                    )

            # 2. Metric evidence
            svc_metrics = [m for m in metrics if m.service_name == cand.service_name]
            for m in svc_metrics:
                if m.status != QualityStatus.VALID:
                    if m.signal_category in cand.supporting_signals:
                        _add(
                            ClassifiedEvidence(
                                candidate_code=cand.candidate_code,
                                evidence_type="METRIC",
                                source_service=cand.service_name,
                                classification="MISSING",
                                rule_id=m.rule_id,
                                data_quality=m.status.value,
                                temporal_relevance=0.0,
                                explanation=m.explanation,
                                external_ref=m.external_ref,
                                observed_at=m.observed_at,
                            )
                        )
                    continue

                if m.signal_category in cand.supporting_signals:
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="METRIC",
                            source_service=cand.service_name,
                            classification="SUPPORTING" if m.is_elevated else "CONTRADICTING",
                            rule_id=m.rule_id,
                            data_quality=m.status.value,
                            temporal_relevance=1.0,
                            explanation=m.explanation,
                            external_ref=m.external_ref,
                            observed_at=m.observed_at,
                        )
                    )

            # 3. Log evidence (deduplicated per service/category/signature)
            if cand.service_name in loki_unavailable_services and "LOG" in cand.required_evidence_types:
                _add(
                    ClassifiedEvidence(
                        candidate_code=cand.candidate_code,
                        evidence_type="LOG",
                        source_service=cand.service_name,
                        classification="MISSING",
                        rule_id="LOG_SOURCE_UNAVAILABLE",
                        data_quality="UNAVAILABLE",
                        temporal_relevance=0.0,
                        explanation=f"Loki logs unavailable for {cand.service_name}.",
                    )
                )
            for log in logs:
                if log.service_name != cand.service_name:
                    continue
                if log.category in cand.supporting_signals:
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="LOG",
                            source_service=cand.service_name,
                            classification="SUPPORTING",
                            rule_id=log.rule_id,
                            data_quality="VALID",
                            temporal_relevance=1.0,
                            explanation=f"{log.category} ({log.occurrence_count}x): {log.sample_redacted[:160]}",
                            external_ref=log.external_ref,
                            observed_at=log.observed_at,
                        )
                    )

            # 4. Trace evidence
            if not tempo_available and "TRACE" in cand.required_evidence_types:
                _add(
                    ClassifiedEvidence(
                        candidate_code=cand.candidate_code,
                        evidence_type="TRACE",
                        source_service=cand.service_name,
                        classification="MISSING",
                        rule_id="TRACE_SOURCE_UNAVAILABLE",
                        data_quality="UNAVAILABLE",
                        temporal_relevance=0.0,
                        explanation="Tempo trace backend unavailable during analysis.",
                    )
                )
            for tr in traces:
                if cand.service_name not in tr.participating_services:
                    continue
                if cand.cause_category == "SLOW_DATABASE" and tr.slowest_db_span_ms is not None:
                    slow = tr.slowest_db_span_ms >= 250.0
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="TRACE",
                            source_service=cand.service_name,
                            classification="SUPPORTING" if slow else "CONTRADICTING",
                            rule_id="TRACE_DB_DURATION",
                            data_quality="VALID",
                            temporal_relevance=1.0,
                            explanation=f"Trace {tr.trace_id} max SQL span={tr.slowest_db_span_ms:.1f}ms.",
                            external_ref=tr.external_ref,
                        )
                    )
                elif cand.cause_category in ("DOWNSTREAM_LATENCY", "NETWORK_DELAY") and tr.slowest_downstream_service:
                    slow = (tr.total_duration_ms or 0.0) >= 1000.0
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="TRACE",
                            source_service=cand.service_name,
                            classification="SUPPORTING" if slow else "NEUTRAL",
                            rule_id="TRACE_DOWNSTREAM_LATENCY",
                            data_quality="VALID",
                            temporal_relevance=1.0,
                            explanation=f"Trace {tr.trace_id} total={tr.total_duration_ms}ms slowest_downstream={tr.slowest_downstream_service}.",
                            external_ref=tr.external_ref,
                        )
                    )
                elif cand.cause_category == "DEPENDENCY_FAILURE" and tr.error_span_count > 0:
                    _add(
                        ClassifiedEvidence(
                            candidate_code=cand.candidate_code,
                            evidence_type="TRACE",
                            source_service=cand.service_name,
                            classification="SUPPORTING",
                            rule_id="TRACE_ERROR_SPAN",
                            data_quality="VALID",
                            temporal_relevance=1.0,
                            explanation=f"Trace {tr.trace_id} contains {tr.error_span_count} error span(s).",
                            external_ref=tr.external_ref,
                        )
                    )

            # Pre-map Phase 8 behavioral invariant evaluations once (deduplicated; symptom-only).
            # Order directly-linked and definitive (FAILED/PASSED) rows ahead of MISSING/NEUTRAL
            # so a generic INSUFFICIENT_EVIDENCE sweep never shadows a confirmed violation.
            sorted_inv_rows = sorted(
                context.invariant_evaluations,
                key=lambda r: (
                    1 if r.get("incident_id") == context.incident_id else 0,
                    1 if str(r.get("status", "")).upper() in ("FAILED", "PASSED") else 0,
                ),
                reverse=True,
            )
            inv_items = map_evaluation_rows_to_rca_evidence(sorted_inv_rows)
            inv_meta: dict[str, dict] = {}
            for r in sorted_inv_rows:
                dk = f"INV:{r.get('invariant_code', '')}:{r.get('service_name', '')}:{r.get('workflow_ref') or 'global'}"
                inv_meta.setdefault(dk, r)
            for b_ev in inv_items:
                if b_ev.service_name != cand.service_name:
                    continue
                applies = (
                    cand.cause_category == b_ev.candidate_category_hint
                    or b_ev.invariant_code in cand.supporting_signals
                    or (
                        b_ev.invariant_code == "INV-06"
                        and cand.cause_category == "DEPENDENCY_FAILURE"
                    )
                )
                if not applies:
                    continue
                raw_row = inv_meta.get(b_ev.dedup_source_key, {})
                dq = str(raw_row.get("data_quality") or ("MISSING" if b_ev.stance == "MISSING" else "VALID"))
                _add(
                    ClassifiedEvidence(
                        candidate_code=cand.candidate_code,
                        evidence_type="INVARIANT",
                        source_service=b_ev.service_name,
                        classification=b_ev.stance,
                        rule_id=b_ev.invariant_code,
                        data_quality=dq,
                        temporal_relevance=1.0 if b_ev.stance in ("SUPPORTING", "CONTRADICTING") else 0.0,
                        explanation=b_ev.summary,
                        external_ref=raw_row.get("external_ref") or b_ev.dedup_source_key,
                        observed_at=raw_row.get("evaluated_at"),
                        is_symptom_only=True,
                    )
                )

            req = cand.required_evidence_types
            bundle.evidence_coverage = round(
                len([t for t in req if t in available_types]) / len(req), 4
            ) if req else 0.0

            missing_types = [t for t in req if t not in available_types]
            if missing_types:
                bundle.unresolved_questions.append(
                    f"Missing {', '.join(missing_types)} evidence for {cand.cause_category} on {cand.service_name}."
                )
            bundles.append(bundle)

        return bundles
