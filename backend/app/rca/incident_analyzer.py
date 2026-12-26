from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.errors import AuraAppError
from ..models.anomaly import Anomaly
from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..models.invariant import InvariantEvaluation
from ..models.service import Service


@dataclass
class IncidentContext:
    incident_id: int
    incident_key: str
    title: str
    source: str  # "MANUAL_TEST" | "MANUAL_OPERATOR" | "AUTO_DETECTED"
    status: str
    severity: str
    primary_service_name: str | None
    primary_service_id: int | None
    affected_services: list[str]
    started_at: datetime
    anomalies: list[dict[str, Any]] = field(default_factory=list)
    existing_evidence: list[dict[str, Any]] = field(default_factory=list)
    invariant_evaluations: list[dict[str, Any]] = field(default_factory=list)
    detector_disagreements: list[str] = field(default_factory=list)
    data_quality_notes: list[str] = field(default_factory=list)


class IncidentAnalyzer:
    """Builds a structured, evidence-grounded IncidentContext from aura_ops metadata."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def build_context(self, incident_id: int) -> IncidentContext:
        inc = self.db.get(Incident, incident_id)
        if inc is None:
            raise AuraAppError("NOT_FOUND", f"Incident {incident_id} not found.", status_code=404)

        primary_svc: Service | None = None
        if inc.primary_service_id is not None:
            primary_svc = self.db.get(Service, inc.primary_service_id)

        anomaly_rows = list(
            self.db.scalars(select(Anomaly).where(Anomaly.incident_id == incident_id).order_by(Anomaly.detected_at.asc())).all()
        )
        ev_rows = list(
            self.db.scalars(
                select(EvidenceReference).where(EvidenceReference.incident_id == incident_id).order_by(EvidenceReference.observed_at.asc())
            ).all()
        )

        affected_set: set[str] = set()
        if primary_svc is not None:
            affected_set.add(primary_svc.name)

        service_name_cache: dict[int, str] = {}
        for row in self.db.scalars(select(Service)).all():
            service_name_cache[row.service_id] = row.name

        anomalies: list[dict[str, Any]] = []
        detectors_seen: set[str] = set()
        quality_notes: list[str] = []

        for a in anomaly_rows:
            svc_name = service_name_cache.get(a.service_id, f"service-{a.service_id}")
            affected_set.add(svc_name)
            detectors_seen.add(a.detector_name)
            if a.data_quality_status != "VALID":
                quality_notes.append(f"anomaly {a.anomaly_id} has quality {a.data_quality_status}")
            anomalies.append(
                {
                    "anomaly_id": a.anomaly_id,
                    "service_name": svc_name,
                    "metric_or_event_key": a.metric_or_event_key,
                    "detector_name": a.detector_name,
                    "detector_version": a.detector_version,
                    "observed_value": float(a.observed_value) if a.observed_value is not None else None,
                    "baseline_value": float(a.baseline_value) if a.baseline_value is not None else None,
                    "anomaly_score": float(a.anomaly_score) if a.anomaly_score is not None else None,
                    "severity": a.severity,
                    "data_quality_status": a.data_quality_status,
                    "detected_at": a.detected_at.replace(tzinfo=timezone.utc) if a.detected_at.tzinfo is None else a.detected_at,
                }
            )

        existing_evidence: list[dict[str, Any]] = []
        for e in ev_rows:
            if not e.is_available:
                quality_notes.append(f"evidence {e.evidence_id} marked unavailable")
            existing_evidence.append(
                {
                    "evidence_id": e.evidence_id,
                    "service_name": service_name_cache.get(e.service_id) if e.service_id else None,
                    "source_type": e.source_type,
                    "stance": e.stance,
                    "external_system": e.external_system,
                    "external_ref": e.external_ref,
                    "metric_name": e.metric_name,
                    "metric_value": float(e.metric_value) if e.metric_value is not None else None,
                    "trace_id": e.trace_id,
                    "summary_redacted": e.summary_redacted,
                    "data_quality_status": e.data_quality_status,
                    "observed_at": e.observed_at.replace(tzinfo=timezone.utc) if e.observed_at.tzinfo is None else e.observed_at,
                }
            )

        # Preserve single-detector disagreement hint when only 1 detector fired on an AUTO_DETECTED incident
        disagreements: list[str] = []
        if inc.source == "AUTO_DETECTED" and len(detectors_seen) == 1:
            only_det = next(iter(detectors_seen))
            disagreements.append(f"Only {only_det} flagged anomalies on this incident (other detectors did not flag).")

        started = inc.started_at.replace(tzinfo=timezone.utc) if inc.started_at.tzinfo is None else inc.started_at
        started_naive = inc.started_at.replace(tzinfo=None)
        win_start = started_naive - timedelta(minutes=15)
        win_end = started_naive + timedelta(minutes=20)
        inv_filters = [InvariantEvaluation.incident_id == incident_id]
        if affected_set:
            inv_filters.append(
                (InvariantEvaluation.service_name.in_(sorted(affected_set)))
                & (InvariantEvaluation.evaluated_at >= win_start)
                & (InvariantEvaluation.evaluated_at <= win_end)
            )
        raw_inv_rows = list(
            self.db.scalars(
                select(InvariantEvaluation)
                .where(or_(*inv_filters))
                .order_by(InvariantEvaluation.evaluated_at.desc(), InvariantEvaluation.evaluation_id.desc())
                .limit(50)
            ).all()
        )
        # Prioritize evaluations directly linked to this incident, then definitive results (FAILED/PASSED)
        # over unlinked INSUFFICIENT_EVIDENCE sweeps, and keep latest per (invariant_code, service_name, workflow_ref).
        def _inv_priority(row: InvariantEvaluation) -> tuple[int, int, datetime, int]:
            linked = 1 if row.incident_id == incident_id else 0
            definitive = 1 if row.status in ("FAILED", "PASSED") else 0
            return (linked, definitive, row.evaluated_at, row.evaluation_id)

        raw_inv_rows.sort(key=_inv_priority, reverse=True)
        invariant_evaluations: list[dict[str, Any]] = []
        seen_inv_keys: set[tuple[str, str, str]] = set()
        for row in raw_inv_rows:
            k = (row.invariant_code, row.service_name, row.workflow_ref or "global")
            if k in seen_inv_keys:
                continue
            seen_inv_keys.add(k)
            if row.status == "INSUFFICIENT_EVIDENCE":
                quality_notes.append(f"invariant {row.invariant_code} ({row.service_name}) has INSUFFICIENT_EVIDENCE")
            ev_refs = row.evidence_refs_json if isinstance(row.evidence_refs_json, list) else []
            invariant_evaluations.append(
                {
                    "evaluation_id": row.evaluation_id,
                    "evaluation_uid": row.evaluation_uid,
                    "invariant_code": row.invariant_code,
                    "service_name": row.service_name,
                    "workflow": row.workflow,
                    "workflow_ref": row.workflow_ref,
                    "status": row.status,
                    "severity": row.severity,
                    "explanation": row.explanation,
                    "observed_summary": row.observed_summary,
                    "data_quality": row.data_quality,
                    "source_type": row.source_type,
                    "external_ref": ev_refs[0] if ev_refs else f"invariant://{row.invariant_code}/{row.evaluation_uid}",
                    "incident_id": row.incident_id,
                    "evaluated_at": row.evaluated_at.replace(tzinfo=timezone.utc)
                    if row.evaluated_at.tzinfo is None
                    else row.evaluated_at,
                }
            )

        return IncidentContext(
            incident_id=inc.incident_id,
            incident_key=inc.incident_key,
            title=inc.title,
            source=inc.source,
            status=inc.status,
            severity=inc.severity,
            primary_service_name=primary_svc.name if primary_svc else None,
            primary_service_id=inc.primary_service_id,
            affected_services=sorted(affected_set),
            started_at=started,
            anomalies=anomalies,
            existing_evidence=existing_evidence,
            invariant_evaluations=invariant_evaluations,
            detector_disagreements=disagreements,
            data_quality_notes=quality_notes,
        )
