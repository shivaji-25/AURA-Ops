from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
from typing import Any
import uuid

from sqlalchemy.orm import Session

from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..database.base import utc_now_naive
from ..models import (
    Anomaly,
    AuditEvent,
    DiagnosticSession,
    EvidenceReference,
    Incident,
    InvariantEvaluation,
    RcaAnalysis,
    RecoveryApproval,
    RecoveryExecution,
    RecoveryVerification,
    RemediationAction,
)
from ..repositories.incident_repo import IncidentRepository
from ..repositories.service_repo import ServiceRepository
from ..schemas.incident import IncidentCreateRequest, IncidentUpdateRequest
from .audit_service import AuditService

# Validated incident lifecycle transitions (aligned with docs/DATA_MODEL.md & API_SPECIFICATION.md)
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"INVESTIGATING", "ESCALATED", "CLOSED"},
    "INVESTIGATING": {"AWAITING_APPROVAL", "ESCALATED", "RESOLVED", "CLOSED"},
    "AWAITING_APPROVAL": {"REMEDIATING", "INVESTIGATING", "ESCALATED", "CLOSED"},
    "REMEDIATING": {"VERIFYING", "ESCALATED"},
    "VERIFYING": {"RESOLVED", "INVESTIGATING", "ESCALATED"},
    "RESOLVED": {"CLOSED", "INVESTIGATING"},
    "ESCALATED": {"INVESTIGATING", "CLOSED"},
    "CLOSED": {"INVESTIGATING"},
}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    # Neutralize spreadsheet formula injection (=, +, -, @, \t, \r)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _infer_category(inc: Incident) -> str:
    corr = (inc.correlation_window_key or "").lower()
    title = (inc.title or "").lower()
    if corr.startswith("health:down:") or "unavailable" in title:
        return "SERVICE_UNAVAILABLE"
    if "invariant" in title or "inv-" in title:
        return "BEHAVIORAL_INVARIANT"
    if "latency" in title or "p95" in title:
        return "HIGH_LATENCY"
    if "error" in title or "5xx" in title:
        return "HTTP_ERROR_SPIKE"
    if "cpu" in title:
        return "HIGH_CPU"
    if "heap" in title or "memory" in title:
        return "HIGH_MEMORY"
    if "pool" in title or "hikari" in title or "database" in title:
        return "DATABASE"
    return "OPERATIONAL" if inc.source == "AUTO_DETECTED" else "MANUAL"


class IncidentService:
    """Incident lifecycle, summary analytics, enrichment, timeline, and CSV export with audit logging."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = IncidentRepository(db)
        self.service_repo = ServiceRepository(db)
        self.audit = AuditService(db)

    def create_incident(self, req: IncidentCreateRequest, *, principal: Principal) -> Incident:
        if req.primary_service_id is not None and self.service_repo.get_by_id(req.primary_service_id) is None:
            raise AuraAppError("NOT_FOUND", f"Service {req.primary_service_id} not found.", status_code=404)

        incident_key = f"INC-{uuid.uuid4().hex[:12].upper()}"
        incident = Incident(
            incident_key=incident_key,
            title=redact_text(req.title, max_length=200),
            description=redact_text(req.description, max_length=2000) if req.description else None,
            severity=req.severity,
            status="OPEN",
            source=req.source,
            primary_service_id=req.primary_service_id,
            is_baseline_known=req.is_baseline_known,
            run_id=req.run_id,
            created_by=principal.subject,
        )
        created = self.repo.create(incident)
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="INCIDENT_OPENED",
            entity_type="incident",
            entity_id=str(created.incident_id),
            incident_id=created.incident_id,
            metadata={"incident_key": created.incident_key, "source": created.source, "severity": created.severity},
        )
        self.db.commit()
        return created

    def get_incident(self, incident_id: int) -> Incident:
        inc = self.repo.get_by_id(incident_id)
        if inc is None:
            raise AuraAppError("NOT_FOUND", f"Incident {incident_id} not found.", status_code=404)
        return inc

    def list_incidents(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        primary_service_id: int | None = None,
        source: str | None = None,
        run_id: str | None = None,
        q: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        critical_only: bool = False,
        sort_by: str = "started_at",
        sort_dir: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        return self.repo.list_filtered(
            status=status,
            severity=severity,
            primary_service_id=primary_service_id,
            source=source,
            run_id=run_id,
            q=q,
            start_utc=start_utc,
            end_utc=end_utc,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
            critical_only=critical_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )

    def list_incidents_enriched(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        items, total = self.list_incidents(**kwargs)
        ids = [i.incident_id for i in items]
        svc_names, ev_counts, rca_flags = self.repo.batch_enrichment_maps(ids)
        now_naive = utc_now_naive()
        out: list[dict[str, Any]] = []
        for i in items:
            end_ts = i.resolved_at or now_naive
            dur_sec = int(max(0, (end_ts - i.started_at).total_seconds())) if i.started_at else None
            out.append(
                {
                    "incident_id": i.incident_id,
                    "incident_key": i.incident_key,
                    "title": i.title,
                    "description": i.description,
                    "severity": i.severity,
                    "status": i.status,
                    "source": i.source,
                    "category": _infer_category(i),
                    "primary_service_id": i.primary_service_id,
                    "service_name": svc_names.get(i.primary_service_id) if i.primary_service_id else None,
                    "correlation_window_key": i.correlation_window_key,
                    "current_entropy": float(i.current_entropy) if i.current_entropy is not None else None,
                    "top_confidence": float(i.top_confidence) if i.top_confidence is not None else None,
                    "is_baseline_known": i.is_baseline_known,
                    "run_id": i.run_id,
                    "created_by": i.created_by,
                    "started_at": _iso(i.started_at),
                    "resolved_at": _iso(i.resolved_at),
                    "created_at": _iso(i.created_at),
                    "updated_at": _iso(i.updated_at),
                    "duration_seconds": dur_sec,
                    "evidence_count": ev_counts.get(i.incident_id, 0),
                    "has_rca": rca_flags.get(i.incident_id, False),
                }
            )
        return out, total

    def get_summary(self, **kwargs: Any) -> dict[str, Any]:
        agg = self.repo.get_summary_aggregates(**kwargs)
        agg["checked_at"] = datetime.now(timezone.utc).isoformat()
        return agg

    def get_timeline(self, incident_id: int) -> dict[str, Any]:
        inc = self.get_incident(incident_id)
        events: list[dict[str, Any]] = []

        if inc.started_at:
            events.append(
                {
                    "ts": _iso(inc.started_at),
                    "type": "INCIDENT_STARTED",
                    "actor": inc.created_by,
                    "summary": f"Incident {inc.incident_key} opened ({inc.severity}, {inc.source}).",
                }
            )
        for a in self.db.query(AuditEvent).filter(AuditEvent.incident_id == incident_id).order_by(AuditEvent.audit_id.asc()).limit(100).all():
            ts = getattr(a, "created_at", None) or getattr(a, "timestamp", None)
            meta = a.metadata_json if isinstance(getattr(a, "metadata_json", None), dict) else {}
            detail = ""
            if a.event_type == "INCIDENT_STATUS_CHANGED":
                detail = f"{meta.get('from')} → {meta.get('to')}: {meta.get('rationale', '')}".strip()
            elif a.event_type == "SERVICE_HEALTH_CHANGED":
                detail = f"{meta.get('service_name')}: {meta.get('previous_status')} → {meta.get('new_status')}"
            else:
                detail = str(meta.get("rationale") or meta.get("health_reason") or a.outcome or "")
            events.append(
                {
                    "ts": _iso(ts),
                    "type": a.event_type,
                    "actor": a.actor_id,
                    "summary": detail[:220],
                }
            )
        if inc.resolved_at:
            events.append(
                {
                    "ts": _iso(inc.resolved_at),
                    "type": "INCIDENT_RESOLVED",
                    "actor": "system",
                    "summary": f"Incident marked {inc.status}.",
                }
            )
        events.sort(key=lambda e: e["ts"] or "")
        return {"incident_id": incident_id, "incident_key": inc.incident_key, "events": events}

    def get_incident_details(self, incident_id: int) -> dict[str, Any]:
        inc = self.get_incident(incident_id)
        svc_names, ev_counts, rca_flags = self.repo.batch_enrichment_maps([incident_id])
        svc_name = svc_names.get(inc.primary_service_id) if inc.primary_service_id else None

        anomalies = [
            {
                "anomaly_id": a.anomaly_id,
                "metric_or_event_key": a.metric_or_event_key,
                "detector_name": a.detector_name,
                "severity": a.severity,
                "observed_value": float(a.observed_value) if a.observed_value is not None else None,
                "baseline_value": float(a.baseline_value) if a.baseline_value is not None else None,
                "detected_at": _iso(a.detected_at),
            }
            for a in self.db.query(Anomaly)
            .filter(Anomaly.incident_id == incident_id)
            .order_by(Anomaly.detected_at.desc())
            .limit(20)
            .all()
        ]
        evidence = [
            {
                "evidence_id": e.evidence_id,
                "source_type": e.source_type,
                "stance": e.stance,
                "summary_redacted": e.summary_redacted,
                "trace_id": e.trace_id,
                "observed_at": _iso(e.observed_at),
            }
            for e in self.db.query(EvidenceReference)
            .filter(EvidenceReference.incident_id == incident_id)
            .order_by(EvidenceReference.observed_at.desc())
            .limit(30)
            .all()
        ]
        rcas = [
            {
                "analysis_id": r.analysis_id,
                "iteration_no": r.iteration_no,
                "analysis_status": r.analysis_status,
                "ranking_version": r.ranking_version,
                "graph_version": r.graph_version,
                "created_at": _iso(r.created_at),
            }
            for r in self.db.query(RcaAnalysis)
            .filter(RcaAnalysis.incident_id == incident_id)
            .order_by(RcaAnalysis.iteration_no.desc())
            .limit(10)
            .all()
        ]
        diags = [
            {
                "session_id": d.session_id,
                "status": d.status,
                "stopping_reason": d.stopping_reason,
                "probes_executed": d.probes_executed,
                "initial_entropy_bits": float(d.initial_entropy_bits) if d.initial_entropy_bits is not None else None,
                "final_entropy_bits": float(d.final_entropy_bits) if d.final_entropy_bits is not None else None,
                "entropy_reduction_bits": float(d.entropy_reduction_bits) if d.entropy_reduction_bits is not None else None,
                "started_at": _iso(d.started_at),
            }
            for d in self.db.query(DiagnosticSession)
            .filter(DiagnosticSession.incident_id == incident_id)
            .order_by(DiagnosticSession.id.desc())
            .limit(10)
            .all()
        ]
        inv_evals = [
            {
                "evaluation_id": ev.evaluation_id,
                "invariant_code": ev.invariant_code,
                "status": ev.status,
                "violation_count": ev.violation_count,
                "evaluated_at": _iso(ev.evaluated_at),
            }
            for ev in self.db.query(InvariantEvaluation)
            .filter(InvariantEvaluation.incident_id == incident_id)
            .order_by(InvariantEvaluation.evaluated_at.desc())
            .limit(15)
            .all()
        ]
        actions = [
            {
                "action_id": ac.action_id,
                "recommendation_uid": ac.recommendation_uid,
                "action_code": ac.action_code,
                "target_service_name": ac.target_service_name,
                "risk_level": ac.risk_level,
                "execution_mode": ac.execution_mode,
                "status": ac.status,
                "created_at": _iso(ac.created_at),
            }
            for ac in self.db.query(RemediationAction)
            .filter(RemediationAction.incident_id == incident_id)
            .order_by(RemediationAction.created_at.desc())
            .limit(10)
            .all()
        ]
        execs = self.db.query(RecoveryExecution).filter(RecoveryExecution.incident_id == incident_id).order_by(RecoveryExecution.started_at.desc()).limit(10).all()
        exec_ids = [ex.rec_execution_id for ex in execs]
        verifs = (
            [
                {
                    "verification_id": v.verification_id,
                    "rec_execution_id": v.rec_execution_id,
                    "status": v.status,
                    "observation_kind": v.observation_kind,
                    "summary": v.summary,
                    "verified_at": _iso(v.verified_at),
                }
                for v in self.db.query(RecoveryVerification)
                .filter(RecoveryVerification.rec_execution_id.in_(exec_ids))
                .order_by(RecoveryVerification.verified_at.desc())
                .all()
            ]
            if exec_ids
            else []
        )
        audits = [
            {
                "audit_id": a.audit_id,
                "event_type": a.event_type,
                "actor_id": a.actor_id,
                "actor_role": a.actor_role,
                "outcome": a.outcome,
                "created_at": _iso(getattr(a, "created_at", None) or getattr(a, "timestamp", None)),
            }
            for a in self.db.query(AuditEvent)
            .filter(AuditEvent.incident_id == incident_id)
            .order_by(AuditEvent.audit_id.desc())
            .limit(30)
            .all()
        ]
        approvals = [
            {
                "approval_id": ap.approval_id,
                "approval_uid": ap.approval_uid,
                "status": ap.status,
                "requested_by": ap.requested_by,
                "decided_by": ap.decided_by,
                "created_at": _iso(ap.created_at),
            }
            for ap in self.db.query(RecoveryApproval)
            .filter(RecoveryApproval.incident_id == incident_id)
            .order_by(RecoveryApproval.created_at.desc())
            .limit(10)
            .all()
        ]
        grafana_url = (
            f"http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service={svc_name}&from=now-1h&to=now"
            if svc_name
            else "http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?from=now-1h&to=now"
        )
        return {
            "incident": {
                "incident_id": inc.incident_id,
                "incident_key": inc.incident_key,
                "title": inc.title,
                "description": inc.description,
                "severity": inc.severity,
                "status": inc.status,
                "source": inc.source,
                "category": _infer_category(inc),
                "primary_service_id": inc.primary_service_id,
                "service_name": svc_name,
                "correlation_window_key": inc.correlation_window_key,
                "started_at": _iso(inc.started_at),
                "resolved_at": _iso(inc.resolved_at),
                "updated_at": _iso(inc.updated_at),
                "created_by": inc.created_by,
                "allowed_transitions": sorted(ALLOWED_TRANSITIONS.get(inc.status, set())),
                "evidence_count": ev_counts.get(incident_id, 0),
                "has_rca": rca_flags.get(incident_id, False),
            },
            "grafana_url": grafana_url,
            "timeline": self.get_timeline(incident_id)["events"],
            "anomalies": anomalies,
            "evidence": evidence,
            "rca_analyses": rcas,
            "diagnostic_sessions": diags,
            "invariant_evaluations": inv_evals,
            "recommendations": actions,
            "approvals": approvals,
            "verifications": verifs,
            "audit_events": audits,
        }

    def export_csv(self, **kwargs: Any) -> str:
        kwargs["limit"] = 500
        kwargs["offset"] = 0
        rows, _ = self.list_incidents_enriched(**kwargs)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "incident_id", "incident_key", "title", "service_name", "category",
            "severity", "status", "source", "started_at", "resolved_at",
            "duration_seconds", "evidence_count", "has_rca",
        ])
        for r in rows:
            writer.writerow([
                _csv_safe(r["incident_id"]),
                _csv_safe(r["incident_key"]),
                _csv_safe(r["title"]),
                _csv_safe(r["service_name"] or ""),
                _csv_safe(r["category"]),
                _csv_safe(r["severity"]),
                _csv_safe(r["status"]),
                _csv_safe(r["source"]),
                _csv_safe(r["started_at"] or ""),
                _csv_safe(r["resolved_at"] or ""),
                _csv_safe(r["duration_seconds"] if r["duration_seconds"] is not None else ""),
                _csv_safe(r["evidence_count"]),
                _csv_safe(r["has_rca"]),
            ])
        return buf.getvalue()

    def transition_status(
        self,
        incident_id: int,
        *,
        target_status: str,
        rationale: str,
        principal: Principal,
    ) -> Incident:
        inc = self.get_incident(incident_id)
        if target_status != inc.status:
            allowed = ALLOWED_TRANSITIONS.get(inc.status, set())
            if target_status not in allowed:
                raise AuraAppError(
                    "INVALID_STATE_TRANSITION",
                    f"Cannot transition incident from {inc.status} to {target_status}.",
                    status_code=409,
                    details={"current_status": inc.status, "allowed_targets": sorted(allowed)},
                )
            previous = inc.status
            inc.status = target_status
            if target_status == "RESOLVED":
                inc.resolved_at = utc_now_naive()
            elif target_status == "INVESTIGATING" and previous in ("RESOLVED", "CLOSED"):
                inc.resolved_at = None
            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="INCIDENT_STATUS_CHANGED",
                entity_type="incident",
                entity_id=str(inc.incident_id),
                incident_id=inc.incident_id,
                metadata={"from": previous, "to": target_status, "rationale": redact_text(rationale, 500)},
            )
            self.db.commit()
        return inc

    def update_incident(self, incident_id: int, req: IncidentUpdateRequest, *, principal: Principal) -> Incident:
        inc = self.get_incident(incident_id)
        changed: dict[str, object] = {}
        if req.title is not None:
            inc.title = redact_text(req.title, 200)
            changed["title"] = inc.title
        if req.description is not None:
            inc.description = redact_text(req.description, 2000)
            changed["description_updated"] = True
        if req.severity is not None:
            inc.severity = req.severity
            changed["severity"] = req.severity
        if req.status is not None and req.status != inc.status:
            return self.transition_status(
                incident_id,
                target_status=req.status,
                rationale=req.rationale or "Updated via PATCH /incidents/{id}",
                principal=principal,
            )
        if changed:
            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="INCIDENT_UPDATED",
                entity_type="incident",
                entity_id=str(inc.incident_id),
                incident_id=inc.incident_id,
                metadata=changed,
            )
            self.db.commit()
        return inc
