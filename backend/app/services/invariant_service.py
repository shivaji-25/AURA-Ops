from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..adapters import PrometheusAdapter
from ..core.redaction import redact_text
from ..core.security import Principal, Role
from ..invariants import (
    BusinessEvidenceCollector,
    BusinessObservation,
    EvaluationStatus,
    EvidenceAvailability,
    InvariantEvaluationEngine,
    InvariantRegistry,
)
from ..models import Anomaly, BehavioralInvariant, EvidenceReference, Incident, InvariantEvaluation, RecoveryApproval, Service
from ..repositories.incident_repo import EXCLUDED_TEST_SOURCES
from .audit_service import AuditService


_eval_inflight_lock = threading.Lock()
_eval_inflight_codes: set[str] = set()


class InvariantService:
    """Orchestrates behavioral invariant registry persistence, evaluation, anomalies, incidents & audit."""

    def __init__(
        self,
        db: Session,
        *,
        registry: InvariantRegistry | None = None,
        engine: InvariantEvaluationEngine | None = None,
        collector: BusinessEvidenceCollector | None = None,
        prometheus: PrometheusAdapter | None = None,
        cooldown_sec: int = 300,
    ) -> None:
        self.db = db
        self.registry = registry or InvariantRegistry()
        self.engine = engine or InvariantEvaluationEngine(registry=self.registry)
        self.collector = collector or BusinessEvidenceCollector(prometheus=prometheus)
        self.cooldown_sec = cooldown_sec
        self.audit = AuditService(db)

    def sync_registry(self) -> int:
        """Idempotently persist all 11 verified CineBook invariants into behavioral_invariants."""
        svc_map = {s.name: s.service_id for s in self.db.query(Service).all()}
        synced = 0
        for inv in self.registry.list_all():
            row = (
                self.db.query(BehavioralInvariant)
                .filter(BehavioralInvariant.invariant_code == inv.invariant_code)
                .first()
            )
            conds = [asdict(c) for c in inv.conditions]
            srcs = list(inv.required_evidence_sources)
            if row is None:
                row = BehavioralInvariant(
                    invariant_code=inv.invariant_code,
                    phase0_alias=inv.phase0_alias,
                    name=inv.name,
                    description=inv.description,
                    category=inv.category.value,
                    target_service_id=svc_map.get(inv.primary_service),
                    primary_service_name=inv.primary_service,
                    workflow=inv.workflow,
                    availability=inv.availability.value,
                    conditions_json=conds,
                    required_sources_json=srcs,
                    source_file_ref=inv.source_file_ref[:255],
                    severity=inv.severity,
                    is_baseline_known=inv.is_baseline_known_defect,
                    evaluation_window_sec=inv.evaluation_window_sec,
                    grace_period_sec=inv.grace_period_sec,
                    is_enabled=inv.is_enabled,
                    version=inv.version,
                )
                self.db.add(row)
                synced += 1
        self.db.commit()
        return synced

    def list_definitions(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for inv in self.registry.list_all():
            d = asdict(inv)
            d["category"] = inv.category.value
            d["availability"] = inv.availability.value
            d["related_services"] = list(inv.related_services)
            d["required_evidence_sources"] = list(inv.required_evidence_sources)
            d["conditions"] = [asdict(c) for c in inv.conditions]
            out.append(d)
        return out

    def get_definition(self, invariant_code: str) -> dict[str, Any]:
        inv = self.registry.get(invariant_code)
        if inv is None:
            raise HTTPException(status_code=404, detail=f"Invariant '{invariant_code}' not found.")
        d = asdict(inv)
        d["category"] = inv.category.value
        d["availability"] = inv.availability.value
        d["related_services"] = list(inv.related_services)
        d["required_evidence_sources"] = list(inv.required_evidence_sources)
        d["conditions"] = [asdict(c) for c in inv.conditions]
        return d

    def evaluate_one(
        self,
        invariant_code: str,
        *,
        observation: BusinessObservation | None = None,
        principal: Principal | None = None,
        trigger_source: str = "MANUAL",
    ) -> InvariantEvaluation:
        inv = self.registry.get(invariant_code)
        if inv is None:
            raise HTTPException(status_code=404, detail=f"Invariant '{invariant_code}' not found.")

        with _eval_inflight_lock:
            if invariant_code in _eval_inflight_codes:
                raise HTTPException(status_code=409, detail=f"Evaluation for '{invariant_code}' is already in progress.")
            _eval_inflight_codes.add(invariant_code)
        try:
            return self._evaluate_one_locked(inv, observation=observation, principal=principal, trigger_source=trigger_source)
        finally:
            with _eval_inflight_lock:
                _eval_inflight_codes.discard(invariant_code)

    def _evaluate_one_locked(
        self,
        inv: Any,
        *,
        observation: BusinessObservation | None = None,
        principal: Principal | None = None,
        trigger_source: str = "MANUAL",
    ) -> InvariantEvaluation:
        invariant_code = inv.invariant_code

        self.sync_registry()
        inv_row = (
            self.db.query(BehavioralInvariant)
            .filter(BehavioralInvariant.invariant_code == invariant_code)
            .first()
        )
        svc_row = self.db.query(Service).filter(Service.name == inv.primary_service).first()

        obs = observation if observation is not None else self.collector.collect(inv)
        res = self.engine.evaluate(inv, obs)

        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        dedup_key = f"{inv.invariant_code}:{res.service_name}:{res.workflow_ref or 'global'}"

        incident_id: int | None = None
        anomaly_id: int | None = None
        evidence_id: int | None = None

        if res.status == EvaluationStatus.FAILED and res.should_create_incident:
            incident_id, evidence_id, anomaly_id = self._persist_violation_artifacts(
                res=res,
                svc_id=svc_row.service_id if svc_row else None,
                dedup_key=dedup_key,
                now_naive=now_naive,
                actor=principal or Principal(subject="invariant-engine", role=Role.SYSTEM_AGENT),
            )

        ev_row = InvariantEvaluation(
            evaluation_uid=res.evaluation_uid,
            invariant_id=inv_row.invariant_id if inv_row else None,
            invariant_code=res.invariant_code,
            invariant_version=res.invariant_version,
            service_id=svc_row.service_id if svc_row else None,
            service_name=res.service_name,
            incident_id=incident_id,
            anomaly_id=anomaly_id,
            evidence_id=evidence_id,
            workflow=res.workflow,
            workflow_ref=res.workflow_ref,
            status=res.status.value,
            anomaly_kind=res.anomaly_kind.value if res.anomaly_kind else None,
            severity=res.severity,
            expected_condition=res.expected_condition,
            observed_summary=res.observed_summary,
            explanation=res.explanation,
            data_quality=res.data_quality,
            evidence_refs_json=list(res.evidence_refs),
            violation_count=res.violation_count,
            http_status=res.http_status,
            infrastructure_status=res.infrastructure_status,
            source_type=res.source_type,
            trigger_source=trigger_source,
            duration_ms=Decimal(str(res.duration_ms)),
            dedup_key=dedup_key,
            evaluated_at=now_naive,
        )
        self.db.add(ev_row)
        self.db.flush()

        actor = principal or Principal(subject="invariant-engine", role=Role.SYSTEM_AGENT)
        # audit_events.outcome is VARCHAR(16); preserve full status in metadata without altering append-only schema.
        audit_outcome = ev_row.status if len(ev_row.status) <= 16 else "INSUFF_EVID"
        self.audit.record(
            actor_id=actor.subject,
            actor_role=actor.role.value,
            event_type="INVARIANT_EVALUATED",
            entity_type="invariant_evaluation",
            entity_id=ev_row.evaluation_uid,
            outcome=audit_outcome,
            incident_id=incident_id,
            metadata={
                "invariant_code": ev_row.invariant_code,
                "evaluation_status": ev_row.status,
                "anomaly_kind": ev_row.anomaly_kind,
                "source_type": ev_row.source_type,
            },
        )
        self.db.commit()
        self.db.refresh(ev_row)
        return ev_row

    def evaluate_all(
        self,
        *,
        principal: Principal | None = None,
        trigger_source: str = "EVALUATE_ALL",
    ) -> list[InvariantEvaluation]:
        out: list[InvariantEvaluation] = []
        for inv in self.registry.list_all(enabled_only=True):
            out.append(
                self.evaluate_one(inv.invariant_code, principal=principal, trigger_source=trigger_source)
            )
        return out

    def _persist_violation_artifacts(
        self,
        *,
        res,
        svc_id: int | None,
        dedup_key: str,
        now_naive: datetime,
        actor: Principal,
    ) -> tuple[int | None, int | None, int | None]:
        """Create deduplicated EvidenceReference, Behavioral Anomaly, and AUTO_DETECTED Incident."""
        cutoff = now_naive - timedelta(seconds=self.cooldown_sec)
        existing_anom = (
            self.db.query(Anomaly)
            .filter(Anomaly.dedup_key == f"INV:{dedup_key}", Anomaly.detected_at >= cutoff)
            .order_by(desc(Anomaly.detected_at))
            .first()
        )
        if existing_anom is not None:
            return existing_anom.incident_id, existing_anom.evidence_id, existing_anom.anomaly_id

        inc_key = f"INC-INV-{uuid.uuid4().hex[:10].upper()}"
        inc = Incident(
            incident_key=inc_key,
            title=f"[{res.invariant_code}] Behavioral violation in {res.service_name}",
            description=redact_text(res.explanation),
            severity=res.severity,
            status="OPEN",
            source="AUTO_DETECTED" if res.source_type != "FIXTURE" else "MANUAL_TEST",
            primary_service_id=svc_id,
            is_baseline_known=res.is_baseline_known_defect,
            created_by=actor.subject,
            started_at=now_naive,
        )
        self.db.add(inc)
        self.db.flush()

        payload_hash = hashlib.sha256(
            f"{res.evaluation_uid}|{res.invariant_code}|{res.observed_summary}".encode("utf-8")
        ).hexdigest()
        ev_ref = EvidenceReference(
            incident_id=inc.incident_id,
            service_id=svc_id,
            source_type="INVARIANT",
            stance="SUPPORTING",
            external_system="INTERNAL",
            external_ref=res.evidence_refs[0] if res.evidence_refs else f"invariant://{res.invariant_code}",
            payload_hash=payload_hash,
            summary_redacted=redact_text(f"{res.invariant_code}: {res.observed_summary}"),
            severity=res.severity,
            data_quality_status=res.data_quality,
            is_available=True,
            observed_at=now_naive,
            collected_at=now_naive,
        )
        self.db.add(ev_ref)
        self.db.flush()

        anom: Anomaly | None = None
        if svc_id is not None:
            anom = Anomaly(
                service_id=svc_id,
                incident_id=inc.incident_id,
                evidence_id=ev_ref.evidence_id,
                signal_type=(res.anomaly_kind.value if res.anomaly_kind else "BEHAVIORAL_ANOMALY")[:24],
                metric_or_event_key=res.invariant_code,
                detector_name="INVARIANT",
                detector_version=f"inv-v{res.invariant_version}.0",
                severity=res.severity,
                observation_window="workflow",
                status="ACTIVE",
                data_quality_status=res.data_quality,
                explanation=redact_text(res.explanation),
                external_ref=ev_ref.external_ref,
                dedup_key=f"INV:{dedup_key}",
                detected_at=now_naive,
            )
            self.db.add(anom)
            self.db.flush()

        return inc.incident_id, ev_ref.evidence_id, anom.anomaly_id if anom else None

    def get_summary(self, *, operational_only: bool = False) -> dict[str, Any]:
        defs = self.registry.list_all()
        ev_filter = (
            [InvariantEvaluation.source_type.notin_(EXCLUDED_TEST_SOURCES)]
            if operational_only
            else []
        )
        counts_q = self.db.query(InvariantEvaluation.status, func.count(InvariantEvaluation.evaluation_id))
        if ev_filter:
            counts_q = counts_q.filter(*ev_filter)
        counts = dict(counts_q.group_by(InvariantEvaluation.status).all())

        # Exact latest status per registered invariant via SQL MAX(evaluation_id) subquery
        latest_sub = (
            self.db.query(
                InvariantEvaluation.invariant_code.label("code"),
                func.max(InvariantEvaluation.evaluation_id).label("max_id"),
            )
        )
        if ev_filter:
            latest_sub = latest_sub.filter(*ev_filter)
        latest_sub = latest_sub.group_by(InvariantEvaluation.invariant_code).subquery()

        latest_statuses: dict[str, str] = {
            code: st
            for code, st in self.db.query(InvariantEvaluation.invariant_code, InvariantEvaluation.status)
            .join(latest_sub, InvariantEvaluation.evaluation_id == latest_sub.c.max_id)
            .all()
        }
        conclusive = sum(1 for st in latest_statuses.values() if st in ("PASSED", "FAILED"))
        ro_enabled = bool(getattr(self.collector, "db_evidence", None) and self.collector.db_evidence.is_enabled)
        return {
            "total_registered": len(defs),
            "live_executable": sum(1 for d in defs if d.availability == EvidenceAvailability.LIVE_API_EXECUTABLE),
            "partial_live_api": sum(1 for d in defs if d.availability == EvidenceAvailability.PARTIAL_LIVE_API),
            "requires_ro_db_approval": sum(1 for d in defs if d.availability == EvidenceAvailability.REQUIRES_RO_DB_APPROVAL),
            "ro_evidence_enabled": ro_enabled,
            "live_conclusive_count": conclusive,
            "conclusive_coverage_pct": round((conclusive / len(defs)) * 100.0, 2) if defs else 0.0,
            "total_evaluations": sum(counts.values()),
            "passed": counts.get(EvaluationStatus.PASSED.value, 0),
            "failed": counts.get(EvaluationStatus.FAILED.value, 0),
            "insufficient_evidence": counts.get(EvaluationStatus.INSUFFICIENT_EVIDENCE.value, 0),
            "not_evaluated": counts.get(EvaluationStatus.NOT_EVALUATED.value, 0),
        }

    def list_evaluations(
        self,
        *,
        status: str | None = None,
        invariant_code: str | None = None,
        source_type: str | None = None,
        severity: str | None = None,
        service_id: int | None = None,
        incident_id: int | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        limit: int = 50,
    ) -> list[InvariantEvaluation]:
        q = self.db.query(InvariantEvaluation)
        if operational_only:
            q = q.filter(InvariantEvaluation.source_type.notin_(EXCLUDED_TEST_SOURCES))
        if linked_approval_only:
            q = q.filter(InvariantEvaluation.incident_id.in_(self.db.query(RecoveryApproval.incident_id)))
        if status:
            q = q.filter(InvariantEvaluation.status == status)
        if invariant_code:
            q = q.filter(InvariantEvaluation.invariant_code == invariant_code)
        if source_type:
            q = q.filter(InvariantEvaluation.source_type == source_type)
        if severity:
            q = q.filter(InvariantEvaluation.severity == severity)
        if service_id is not None:
            q = q.filter(InvariantEvaluation.service_id == service_id)
        if incident_id is not None:
            q = q.filter(InvariantEvaluation.incident_id == incident_id)
        return q.order_by(desc(InvariantEvaluation.evaluated_at), desc(InvariantEvaluation.evaluation_id)).limit(limit).all()
