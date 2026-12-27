from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from ..core.redaction import redact_text
from .base import (
    BehavioralInvariantDef,
    BusinessObservation,
    EvaluationStatus,
    InvariantEvaluationResult,
)
from .condition_evaluator import evaluate_condition
from .registry import InvariantRegistry
from .result_classifier import classify_anomaly_kind, derive_behavioral_severity
from .temporal_validator import TemporalConsistencyValidator


class InvariantEvaluationEngine:
    """Evaluates registered behavioral invariants against sanitized observations."""

    def __init__(
        self,
        registry: InvariantRegistry | None = None,
        temporal_validator: TemporalConsistencyValidator | None = None,
    ) -> None:
        self.registry = registry or InvariantRegistry()
        self.temporal = temporal_validator or TemporalConsistencyValidator()

    def evaluate(
        self,
        invariant: BehavioralInvariantDef,
        obs: BusinessObservation,
        *,
        now_utc: datetime | None = None,
    ) -> InvariantEvaluationResult:
        t0 = time.perf_counter()
        now = now_utc or datetime.now(timezone.utc)
        uid = f"EVAL-{uuid.uuid4().hex[:12].upper()}"
        expected_desc = "; ".join(c.description or f"{c.field_path} {c.operator}" for c in invariant.conditions)
        ev_refs = (obs.external_ref,) if obs.external_ref else ()

        # 1. Disabled invariant -> NOT_EVALUATED
        if not invariant.is_enabled:
            return self._build(
                uid, invariant, obs, EvaluationStatus.NOT_EVALUATED, None,
                expected_desc, "Invariant is disabled.", "Invariant skipped because is_enabled=False.",
                "VALID", ev_refs, 0, now, t0, False,
            )

        # 2. Temporal / grace period / staleness / duplicate checks
        t_res = self.temporal.validate(invariant, obs, now_utc=now)
        if t_res.state == "DUPLICATE":
            return self._build(
                uid, invariant, obs, EvaluationStatus.NOT_EVALUATED, None,
                expected_desc, t_res.reason, "Duplicate observation suppressed to prevent double counting.",
                "VALID", ev_refs, 0, now, t0, False,
            )
        if t_res.state == "PENDING_GRACE":
            return self._build(
                uid, invariant, obs, EvaluationStatus.INSUFFICIENT_EVIDENCE, None,
                expected_desc, t_res.reason, "Async operation still inside grace period; not marked FAILED.",
                "PENDING", ev_refs, 0, now, t0, False,
            )
        if t_res.state == "STALE":
            return self._build(
                uid, invariant, obs, EvaluationStatus.INSUFFICIENT_EVIDENCE, None,
                expected_desc, t_res.reason, "Stale evidence cannot confirm pass or violation.",
                "STALE", ev_refs, 0, now, t0, False,
            )

        # 3. Precondition check (only evaluate if workflow precondition applies)
        if invariant.precondition_field:
            if invariant.precondition_field not in obs.data:
                if obs.external_ref and obs.external_ref.startswith("ro_db://aura_ops_ro_views/"):
                    reason_text = (
                        "Approved read-only evidence view requires additional correlation data "
                        "(not treated as PASSED or FAILED)."
                    )
                elif obs.external_ref and obs.external_ref.endswith("#empty"):
                    reason_text = (
                        "Approved read-only evidence view returned no eligible CineBook workflow rows "
                        "(not treated as PASSED or FAILED)."
                    )
                elif obs.external_ref and obs.external_ref.startswith("ro_db://unavailable/"):
                    reason_text = "Read-only evidence database temporarily unavailable (not treated as PASSED or FAILED)."
                elif obs.external_ref and obs.external_ref.startswith("blocked://"):
                    reason_text = "Required workflow evidence unavailable (RO DB view approval required)."
                else:
                    reason_text = "Required workflow evidence unavailable (not treated as PASSED or FAILED)."
                return self._build(
                    uid, invariant, obs, EvaluationStatus.INSUFFICIENT_EVIDENCE, None,
                    expected_desc,
                    f"Precondition field '{invariant.precondition_field}' missing.",
                    reason_text,
                    "MISSING", ev_refs, 0, now, t0, False,
                )
            if not bool(obs.data[invariant.precondition_field]):
                return self._build(
                    uid, invariant, obs, EvaluationStatus.NOT_EVALUATED, None,
                    expected_desc,
                    f"Precondition '{invariant.precondition_field}' is False.",
                    "Workflow precondition does not apply to this observation.",
                    "VALID", ev_refs, 0, now, t0, False,
                )

        # 4. Evaluate declarative conditions (no eval()/exec()/arbitrary SQL)
        outcomes = [evaluate_condition(c, obs.data) for c in invariant.conditions]
        failed = [o for o in outcomes if o.status == "FAILED"]
        missing = [o for o in outcomes if o.status == "MISSING"]

        summary = redact_text("; ".join(o.message for o in outcomes))

        if failed:
            status = EvaluationStatus.FAILED
            data_q = "VALID"
            kind = classify_anomaly_kind(
                eval_status=status,
                infrastructure_status=obs.infrastructure_status,
                http_status=obs.http_status,
            )
            explanation = (
                f"Invariant {invariant.invariant_code} violated ({len(failed)}/{len(outcomes)} condition(s) failed)"
                + (" while infrastructure appeared NORMAL / HTTP 200." if obs.http_status == 200 and obs.infrastructure_status == "NORMAL" else ".")
            )
            return self._build(
                uid, invariant, obs, status, kind, expected_desc, summary, explanation,
                data_q, ev_refs, len(failed), now, t0, True,
            )

        if missing:
            return self._build(
                uid, invariant, obs, EvaluationStatus.INSUFFICIENT_EVIDENCE, None,
                expected_desc, summary,
                f"Missing {len(missing)}/{len(outcomes)} required field(s); missing evidence is never treated as PASSED or FAILED.",
                "MISSING", ev_refs, 0, now, t0, False,
            )

        return self._build(
            uid, invariant, obs, EvaluationStatus.PASSED, None,
            expected_desc, summary,
            f"All {len(outcomes)} condition(s) satisfied for {invariant.invariant_code}.",
            "VALID", ev_refs, 0, now, t0, False,
        )

    def _build(
        self,
        uid: str,
        invariant: BehavioralInvariantDef,
        obs: BusinessObservation,
        status: EvaluationStatus,
        anomaly_kind,
        expected_desc: str,
        observed_summary: str,
        explanation: str,
        data_quality: str,
        ev_refs: tuple[str, ...],
        violation_count: int,
        evaluated_at: datetime,
        t0: float,
        should_create_incident: bool,
    ) -> InvariantEvaluationResult:
        sev = derive_behavioral_severity(
            base_severity=invariant.severity,
            is_baseline_known_defect=invariant.is_baseline_known_defect,
            anomaly_kind=anomaly_kind,
        )
        return InvariantEvaluationResult(
            evaluation_uid=uid,
            invariant_code=invariant.invariant_code,
            invariant_version=invariant.version,
            service_name=obs.service_name or invariant.primary_service,
            workflow=obs.workflow or invariant.workflow,
            workflow_ref=redact_text(obs.workflow_ref) if obs.workflow_ref else None,
            status=status,
            severity=sev,
            anomaly_kind=anomaly_kind,
            expected_condition=expected_desc,
            observed_summary=observed_summary,
            explanation=explanation,
            data_quality=data_quality,
            evidence_refs=ev_refs,
            http_status=obs.http_status,
            infrastructure_status=obs.infrastructure_status,
            violation_count=violation_count,
            is_baseline_known_defect=invariant.is_baseline_known_defect,
            source_type=obs.source_type,
            evaluated_at=evaluated_at,
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            should_create_incident=should_create_incident,
        )
