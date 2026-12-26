from __future__ import annotations

from dataclasses import dataclass

from .base import EvaluationStatus, InvariantEvaluationResult


@dataclass(frozen=True)
class BehavioralRcaEvidence:
    """Behavioral invariant evidence item formatted for Phase 6 RCA consumption.

    NOTE: An invariant violation is an observed SYMPTOM, NOT an established root cause.
    `dedup_source_key` prevents double counting when the same observation also generated
    an operational evidence item.
    """

    invariant_code: str
    service_name: str
    stance: str  # "SUPPORTING" | "CONTRADICTING" | "MISSING" | "NEUTRAL"
    candidate_category_hint: str
    summary: str
    dedup_source_key: str
    is_symptom_only: bool = True


_INVARIANT_CAUSE_HINTS: dict[str, str] = {
    "INV-01": "DATA_CONSISTENCY_VIOLATION",
    "INV-02": "DATA_CONSISTENCY_VIOLATION",
    "INV-03": "CROSS_SERVICE_TX_MISMATCH",
    "INV-04": "TX_ROLLBACK_STATE_LOSS",
    "INV-05": "BUSINESS_RULE_VIOLATION",
    "INV-06": "AUTHORIZATION_POLICY_BYPASS",
    "INV-07": "AUTHORIZATION_POLICY_BYPASS",
    "INV-08": "TEMPORAL_SCHEDULING_CONFLICT",
    "INV-09": "VALIDATION_GAP",
    "INV-10": "SETTLEMENT_OVERPAYMENT_RISK",
    "INV-11": "CONFIG_INTEGRITY_VIOLATION",
}


def map_evaluations_to_rca_evidence(
    evaluations: list[InvariantEvaluationResult],
    *,
    existing_source_keys: set[str] | None = None,
) -> list[BehavioralRcaEvidence]:
    """Convert invariant evaluation results into deduplicated Phase 6 RCA evidence items."""
    seen = set(existing_source_keys or set())
    items: list[BehavioralRcaEvidence] = []
    for ev in evaluations:
        dedup_key = f"INV:{ev.invariant_code}:{ev.service_name}:{ev.workflow_ref or 'global'}"
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        if ev.status == EvaluationStatus.FAILED:
            stance = "SUPPORTING"
        elif ev.status == EvaluationStatus.PASSED:
            stance = "CONTRADICTING"
        elif ev.status == EvaluationStatus.INSUFFICIENT_EVIDENCE:
            stance = "MISSING"
        else:
            stance = "NEUTRAL"

        items.append(
            BehavioralRcaEvidence(
                invariant_code=ev.invariant_code,
                service_name=ev.service_name,
                stance=stance,
                candidate_category_hint=_INVARIANT_CAUSE_HINTS.get(ev.invariant_code, "UNKNOWN_CAUSE"),
                summary=ev.explanation,
                dedup_source_key=dedup_key,
                is_symptom_only=True,
            )
        )
    return items


def map_evaluation_rows_to_rca_evidence(
    rows: list[dict],
    *,
    existing_source_keys: set[str] | None = None,
) -> list[BehavioralRcaEvidence]:
    """Convert persisted InvariantEvaluation dicts into deduplicated RCA evidence items.

    Preserves all four stances (`SUPPORTING`, `CONTRADICTING`, `MISSING`, `NEUTRAL`),
    never treats a behavioral symptom as a proven root cause, and suppresses duplicate
    observations sharing the same `(invariant_code, service_name, workflow_ref)` key.
    """
    seen = set(existing_source_keys or set())
    items: list[BehavioralRcaEvidence] = []
    for row in rows:
        code = str(row.get("invariant_code", "")).strip()
        svc = str(row.get("service_name", "")).strip()
        wf_ref = row.get("workflow_ref") or "global"
        dedup_key = f"INV:{code}:{svc}:{wf_ref}"
        if not code or not svc or dedup_key in seen:
            continue
        seen.add(dedup_key)

        raw_status = str(row.get("status", "")).upper()
        if raw_status == EvaluationStatus.FAILED.value:
            stance = "SUPPORTING"
        elif raw_status == EvaluationStatus.PASSED.value:
            stance = "CONTRADICTING"
        elif raw_status == EvaluationStatus.INSUFFICIENT_EVIDENCE.value:
            stance = "MISSING"
        else:
            stance = "NEUTRAL"

        src = row.get("source_type") or "UNKNOWN"
        summary = str(row.get("explanation") or row.get("observed_summary") or f"{code}: {raw_status}")
        items.append(
            BehavioralRcaEvidence(
                invariant_code=code,
                service_name=svc,
                stance=stance,
                candidate_category_hint=_INVARIANT_CAUSE_HINTS.get(code, "UNKNOWN_CAUSE"),
                summary=f"[{src}; symptom_only=true] {summary}",
                dedup_source_key=dedup_key,
                is_symptom_only=True,
            )
        )
    return items


def invariant_cause_hint(invariant_code: str) -> str:
    return _INVARIANT_CAUSE_HINTS.get(invariant_code, "UNKNOWN_CAUSE")
