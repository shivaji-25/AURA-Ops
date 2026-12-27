from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import re
from typing import Any
from urllib.parse import quote, urlencode

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters import AdapterQueryError, AdapterUnavailableError, LokiAdapter, TempoAdapter
from ..core.config import get_settings
from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..models.anomaly import Anomaly
from ..models.diagnostic import ProbeExecution
from ..models.evidence import EvidenceReference
from ..models.invariant import InvariantEvaluation
from ..models.remediation import RecoveryExecution, RecoveryVerification
from ..models.root_cause_candidate import RcaAnalysis
from ..normalization import compute_payload_hash, to_utc
from ..repositories.evidence_repo import EvidenceRepository
from ..repositories.incident_repo import IncidentRepository
from ..repositories.service_repo import ServiceRepository
from ..schemas.evidence import EvidenceCreateRequest, EvidenceDto
from .audit_service import AuditService

_TRACE_ID_RE = re.compile(r"^[0-9a-f]{16,32}$")


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    d = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return d.isoformat()


def _grafana_links(service_name: str | None, obs_dt: datetime | None, trace_id: str | None) -> dict[str, str]:
    base = get_settings().grafana_url.rstrip("/")
    end_dt = (obs_dt.replace(tzinfo=timezone.utc) if obs_dt and obs_dt.tzinfo is None else obs_dt) or datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(minutes=15)
    end_win = end_dt + timedelta(minutes=10)
    params: dict[str, Any] = {"from": int(start_dt.timestamp() * 1000), "to": int(end_win.timestamp() * 1000)}
    if service_name:
        params["var-service"] = service_name
    links = {
        "dashboard_url": f"{base}/d/cinebook-app-obs/cinebook-application-observability?{urlencode(params)}",
    }
    if trace_id:
        left = json.dumps({"datasource": "aura-tempo", "queries": [{"queryType": "traceql", "query": trace_id}]})
        links["tempo_trace_url"] = f"{base}/explore?orgId=1&left={quote(left, safe='')}"
    if service_name:
        left = json.dumps({"datasource": "aura-loki", "queries": [{"expr": f'{{service="{service_name}"}}'}]})
        links["loki_logs_url"] = f"{base}/explore?orgId=1&left={quote(left, safe='')}"
    return links


class EvidenceService:
    """Deduplicated, redacted evidence reference management and cross-modality correlation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = EvidenceRepository(db)
        self.incident_repo = IncidentRepository(db)
        self.service_repo = ServiceRepository(db)
        self.audit = AuditService(db)

    def enrich_dto(self, row: EvidenceReference, svc_names: dict[int, str] | None = None) -> EvidenceDto:
        names = svc_names if svc_names is not None else self.repo.service_names_map()
        dto = EvidenceDto.model_validate(row)
        dto.service_name = names.get(row.service_id) if row.service_id is not None else None
        return dto

    def register_evidence(self, req: EvidenceCreateRequest, *, principal: Principal) -> tuple[EvidenceReference, bool]:
        if req.incident_id is not None and self.incident_repo.get_by_id(req.incident_id) is None:
            raise AuraAppError("NOT_FOUND", f"Incident {req.incident_id} not found.", status_code=404)

        service_id: int | None = None
        if req.service_name is not None:
            svc = self.service_repo.get_by_name(req.service_name)
            if svc is None:
                raise AuraAppError("NOT_FOUND", f"Service '{req.service_name}' not found.", status_code=404)
            service_id = svc.service_id

        observed_utc = to_utc(req.observed_at or datetime.now(timezone.utc)).replace(tzinfo=None)
        summary_redacted = redact_text(req.summary, max_length=1000)
        payload_hash = compute_payload_hash(
            {
                "incident_id": req.incident_id,
                "service_id": service_id,
                "source_type": req.source_type,
                "external_system": req.external_system,
                "external_ref": req.external_ref,
                "metric_name": req.metric_name,
                "metric_value": str(req.metric_value) if req.metric_value is not None else None,
                "trace_id": req.trace_id,
                "summary": summary_redacted,
                "observed_at": observed_utc.isoformat(),
            }
        )

        duplicate = self.repo.find_duplicate(incident_id=req.incident_id, payload_hash=payload_hash)
        if duplicate is not None:
            return duplicate, False

        evidence = EvidenceReference(
            incident_id=req.incident_id,
            service_id=service_id,
            source_type=req.source_type,
            stance=req.stance,
            external_system=req.external_system,
            external_ref=req.external_ref,
            payload_hash=payload_hash,
            summary_redacted=summary_redacted,
            metric_name=req.metric_name,
            metric_value=req.metric_value,
            unit=req.unit,
            severity=req.severity,
            trace_id=req.trace_id,
            span_id=req.span_id,
            correlation_id=req.correlation_id or req.trace_id,
            data_quality_status=req.data_quality_status,
            is_available=req.is_available,
            observed_at=observed_utc,
        )
        try:
            created = self.repo.create(evidence)
            self.audit.record(
                actor_id=principal.subject,
                actor_role=principal.role.value,
                event_type="EVIDENCE_REGISTERED",
                entity_type="evidence_reference",
                entity_id=str(created.evidence_id),
                incident_id=req.incident_id,
                metadata={
                    "source_type": created.source_type,
                    "external_system": created.external_system,
                    "data_quality_status": created.data_quality_status,
                    "submitted_mode": "MANUAL_OPERATOR",
                },
            )
            self.db.commit()
            return created, True
        except IntegrityError:
            # Concurrency-safe dedup against uk_evidence_incident_hash
            self.db.rollback()
            existing = self.repo.find_duplicate(incident_id=req.incident_id, payload_hash=payload_hash)
            if existing is not None:
                return existing, False
            raise

    def get_evidence(self, evidence_id: int) -> EvidenceReference:
        ev = self.repo.get_by_id(evidence_id)
        if ev is None:
            raise AuraAppError("NOT_FOUND", f"Evidence {evidence_id} not found.", status_code=404)
        return ev

    def get_detail_bundle(self, evidence_id: int) -> dict[str, Any]:
        ev = self.get_evidence(evidence_id)
        svc_names = self.repo.service_names_map()
        dto = self.enrich_dto(ev, svc_names)
        links = _grafana_links(dto.service_name, ev.observed_at, ev.trace_id)

        related_by_trace: list[dict[str, Any]] = []
        if ev.trace_id:
            rel_rows = list(
                self.db.scalars(
                    select(EvidenceReference)
                    .where(EvidenceReference.trace_id == ev.trace_id, EvidenceReference.evidence_id != ev.evidence_id)
                    .order_by(EvidenceReference.observed_at.asc())
                    .limit(20)
                ).all()
            )
            related_by_trace = [self.enrich_dto(r, svc_names).model_dump(mode="json") for r in rel_rows]

        return {
            "evidence": dto.model_dump(mode="json"),
            "availability_state": "AVAILABLE" if ev.is_available else "UNAVAILABLE",
            "grafana_links": links,
            "related_by_trace": related_by_trace,
        }

    def list_evidence(
        self,
        *,
        incident_id: int | None = None,
        service_id: int | None = None,
        source_type: str | None = None,
        external_system: str | None = None,
        stance: str | None = None,
        data_quality_status: str | None = None,
        is_available: bool | None = None,
        trace_id: str | None = None,
        q: str | None = None,
        from_utc: datetime | None = None,
        to_utc: datetime | None = None,
        operational_only: bool = False,
        linked_approval_only: bool = False,
        sort_by: str = "observed_at",
        sort_dir: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EvidenceReference], int]:
        return self.repo.list_filtered(
            incident_id=incident_id,
            service_id=service_id,
            source_type=source_type,
            external_system=external_system,
            stance=stance,
            data_quality_status=data_quality_status,
            is_available=is_available,
            trace_id=trace_id,
            q=q,
            from_utc=from_utc.replace(tzinfo=None) if from_utc else None,
            to_utc=to_utc.replace(tzinfo=None) if to_utc else None,
            operational_only=operational_only,
            linked_approval_only=linked_approval_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )

    def get_summary(self, **kwargs: Any) -> dict[str, Any]:
        for key in ("from_utc", "to_utc"):
            if kwargs.get(key) is not None:
                kwargs[key] = kwargs[key].replace(tzinfo=None)
        return self.repo.get_summary(**kwargs)

    def get_unified_timeline(self, *, incident_id: int | None = None, limit: int = 60) -> list[dict[str, Any]]:
        """Chronological investigation timeline combining all persisted modalities by observation time."""
        svc_map = self.repo.service_names_map()
        events: list[dict[str, Any]] = []

        ev_q = select(EvidenceReference).order_by(desc(EvidenceReference.observed_at)).limit(limit)
        if incident_id is not None:
            ev_q = ev_q.where(EvidenceReference.incident_id == incident_id)
        for e in self.db.scalars(ev_q).all():
            events.append({
                "kind": f"EVIDENCE_{e.source_type}",
                "id": f"EVD-{e.evidence_id}",
                "incident_id": e.incident_id,
                "service_name": svc_map.get(e.service_id) if e.service_id else None,
                "status": e.stance,
                "quality": e.data_quality_status,
                "summary": e.summary_redacted[:240],
                "observed_at": _iso_utc(e.observed_at),
                "trace_id": e.trace_id,
                "source": e.external_system,
            })

        an_q = select(Anomaly).order_by(desc(Anomaly.detected_at)).limit(25)
        if incident_id is not None:
            an_q = an_q.where(Anomaly.incident_id == incident_id)
        for a in self.db.scalars(an_q).all():
            events.append({
                "kind": "ANOMALY",
                "id": f"ANM-{a.anomaly_id}",
                "incident_id": a.incident_id,
                "service_name": svc_map.get(a.service_id) if a.service_id else None,
                "status": a.severity,
                "quality": a.data_quality_status,
                "summary": f"{a.detector_name} flagged {a.metric_or_event_key} (score={a.anomaly_score})",
                "observed_at": _iso_utc(a.detected_at),
                "trace_id": None,
                "source": a.detector_name,
            })

        inv_q = select(InvariantEvaluation).order_by(desc(InvariantEvaluation.evaluated_at)).limit(20)
        if incident_id is not None:
            inv_q = inv_q.where(InvariantEvaluation.incident_id == incident_id)
        for iv in self.db.scalars(inv_q).all():
            events.append({
                "kind": "INVARIANT",
                "id": f"INV-{iv.evaluation_id}",
                "incident_id": iv.incident_id,
                "service_name": iv.service_name,
                "status": iv.status,
                "quality": iv.data_quality,
                "summary": f"{iv.invariant_code}: {iv.observed_summary[:180]}",
                "observed_at": _iso_utc(iv.evaluated_at),
                "trace_id": None,
                "source": iv.source_type,
            })

        pr_q = select(ProbeExecution).order_by(desc(ProbeExecution.executed_at)).limit(20)
        if incident_id is not None:
            pr_q = pr_q.where(ProbeExecution.incident_id == incident_id)
        for p in self.db.scalars(pr_q).all():
            events.append({
                "kind": "DIAGNOSTIC_PROBE",
                "id": f"PRB-{p.execution_id}",
                "incident_id": p.incident_id,
                "service_name": p.target_service,
                "status": p.outcome_label,
                "quality": p.exec_status,
                "summary": f"{p.probe_code}: {p.summary_redacted[:180]}",
                "observed_at": _iso_utc(p.executed_at),
                "trace_id": None,
                "source": "DIAGNOSTICS",
            })

        rca_q = select(RcaAnalysis).order_by(desc(RcaAnalysis.created_at)).limit(15)
        if incident_id is not None:
            rca_q = rca_q.where(RcaAnalysis.incident_id == incident_id)
        for ra in self.db.scalars(rca_q).all():
            events.append({
                "kind": "RCA_ANALYSIS",
                "id": ra.analysis_id,
                "incident_id": ra.incident_id,
                "service_name": None,
                "status": ra.analysis_status,
                "quality": ra.ranking_version,
                "summary": f"RCA iteration #{ra.iteration_no} ({ra.ranking_version})",
                "observed_at": _iso_utc(ra.created_at),
                "trace_id": None,
                "source": "RCA_ENGINE",
            })

        rv_q = (
            select(RecoveryVerification, RecoveryExecution.incident_id, RecoveryExecution.scenario, RecoveryExecution.execution_mode)
            .join(RecoveryExecution, RecoveryVerification.rec_execution_id == RecoveryExecution.rec_execution_id)
            .order_by(desc(RecoveryVerification.verified_at))
            .limit(15)
        )
        if incident_id is not None:
            rv_q = rv_q.where(RecoveryExecution.incident_id == incident_id)
        for rv, iid, scen, mode in self.db.execute(rv_q).all():
            events.append({
                "kind": "RECOVERY_VERIFICATION",
                "id": f"VER-{rv.verification_id}",
                "incident_id": iid,
                "service_name": None,
                "status": rv.status,
                "quality": mode,
                "summary": f"[{mode}] {scen}: {rv.summary[:160]}",
                "observed_at": _iso_utc(rv.verified_at),
                "trace_id": None,
                "source": "SIMULATION_ONLY",
            })

        events.sort(key=lambda e: e.get("observed_at") or "", reverse=True)
        return events[:limit]

    def list_recovery_evidence(self, *, incident_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
        q = (
            select(RecoveryVerification, RecoveryExecution)
            .join(RecoveryExecution, RecoveryVerification.rec_execution_id == RecoveryExecution.rec_execution_id)
            .order_by(desc(RecoveryVerification.verified_at))
            .limit(limit)
        )
        if incident_id is not None:
            q = q.where(RecoveryExecution.incident_id == incident_id)
        items = []
        for rv, ex in self.db.execute(q).all():
            items.append({
                "verification_id": rv.verification_id,
                "rec_execution_id": ex.rec_execution_id,
                "execution_uid": ex.execution_uid,
                "incident_id": ex.incident_id,
                "action_id": ex.action_id,
                "execution_mode": ex.execution_mode,
                "observation_kind": rv.observation_kind,
                "scenario": ex.scenario,
                "execution_status": ex.status,
                "verification_status": rv.status,
                "health_check_passed": rv.health_check_passed,
                "metrics_stable": rv.metrics_stable,
                "invariants_passed": rv.invariants_passed,
                "summary": rv.summary,
                "verified_at": _iso_utc(rv.verified_at),
            })
        return items

    def correlate_by_trace(self, trace_id: str, *, loki: LokiAdapter, tempo: TempoAdapter) -> dict[str, Any]:
        if not _TRACE_ID_RE.match(trace_id):
            raise AuraAppError("INVALID_TRACE_ID", "trace_id must be 16-32 lowercase hex characters.", status_code=400)

        svc_names = self.repo.service_names_map()
        db_rows = list(
            self.db.scalars(
                select(EvidenceReference)
                .where(EvidenceReference.trace_id == trace_id)
                .order_by(EvidenceReference.observed_at.asc())
            ).all()
        )
        db_evidence = [self.enrich_dto(r, svc_names).model_dump(mode="json") for r in db_rows]

        tempo_available = False
        trace_detail: dict[str, Any] | None = None
        services: list[str] = sorted({e["service_name"] for e in db_evidence if e.get("service_name")})
        try:
            parsed = tempo.get_trace(trace_id)
            tempo_available = True
            services = sorted(set(services) | set(parsed.participating_services))
            by_id = {sp.span_id: sp for sp in parsed.spans if sp.span_id}
            # Compute hierarchy depth safely (cycle-protected) and flag incomplete traces
            def _depth(span_id: str | None) -> int:
                d = 0
                cur = span_id
                seen: set[str] = set()
                while cur and cur in by_id and cur not in seen and d < 12:
                    seen.add(cur)
                    pid = by_id[cur].parent_span_id
                    if not pid or pid not in by_id:
                        break
                    cur = pid
                    d += 1
                return d

            is_incomplete = any(
                (sp.duration_ms is None) or (sp.parent_span_id is not None and sp.parent_span_id not in by_id)
                for sp in parsed.spans
            ) or len(parsed.spans) == 0

            ordered_spans = sorted(
                parsed.spans,
                key=lambda s: (s.start_ms if s.start_ms is not None else 0.0, _depth(s.span_id)),
            )
            trace_detail = {
                "trace_id": parsed.trace_id,
                "root_service": parsed.root_service,
                "root_operation": parsed.root_operation,
                "duration_ms": parsed.duration_ms,
                "participating_services": parsed.participating_services,
                "error_span_count": parsed.error_span_count,
                "is_incomplete": is_incomplete,
                "spans": [
                    {
                        "span_id": sp.span_id,
                        "parent_span_id": sp.parent_span_id,
                        "depth": _depth(sp.span_id),
                        "service_name": sp.service_name,
                        "operation_name": sp.operation_name,
                        "duration_ms": sp.duration_ms,
                        "start_ms": sp.start_ms,
                        "end_ms": sp.end_ms,
                        "is_error": sp.is_error,
                    }
                    for sp in ordered_spans
                ],
            }
        except (AdapterUnavailableError, AdapterQueryError):
            tempo_available = False

        loki_available = True
        correlated_logs: list[dict[str, Any]] = []
        end_utc = datetime.now(timezone.utc)
        start_utc = end_utc - timedelta(hours=6)
        if not services:
            try:
                loki_available = bool(loki.health_check())
            except Exception:
                loki_available = False
        for svc in services[:4]:
            try:
                sigs = loki.query_logs(service=svc, start_utc=start_utc, end_utc=end_utc, limit=30)
                for sig in sigs:
                    if sig.trace_id == trace_id or trace_id in (sig.summary_redacted or ""):
                        correlated_logs.append({
                            "service": svc,
                            "observed_at": _iso_utc(sig.observed_at),
                            "severity": sig.severity,
                            "trace_id": sig.trace_id,
                            "summary_redacted": sig.summary_redacted,
                        })
            except (AdapterUnavailableError, AdapterQueryError):
                loki_available = False

        links = _grafana_links(services[0] if services else None, end_utc, trace_id)
        return {
            "trace_id": trace_id,
            "evidence_count": len(db_evidence),
            "db_evidence": db_evidence,
            "tempo_available": tempo_available,
            "trace": trace_detail,
            "loki_available": loki_available,
            "correlated_logs": correlated_logs[:50],
            "grafana_links": links,
        }

    def export_csv(self, **kwargs: Any) -> str:
        items, _ = self.list_evidence(limit=200, offset=0, **kwargs)
        svc_names = self.repo.service_names_map()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "evidence_id", "observed_at", "incident_id", "service_name", "source_type",
            "external_system", "stance", "metric_name", "metric_value", "unit",
            "data_quality_status", "is_available", "trace_id", "span_id", "summary_redacted",
        ])
        for r in items:
            writer.writerow([
                r.evidence_id,
                _iso_utc(r.observed_at),
                r.incident_id if r.incident_id is not None else "",
                _csv_safe(svc_names.get(r.service_id) if r.service_id else ""),
                _csv_safe(r.source_type),
                _csv_safe(r.external_system),
                _csv_safe(r.stance),
                _csv_safe(r.metric_name),
                "" if r.metric_value is None else str(r.metric_value),
                _csv_safe(r.unit),
                _csv_safe(r.data_quality_status),
                r.is_available,
                _csv_safe(r.trace_id),
                _csv_safe(r.span_id),
                _csv_safe(r.summary_redacted),
            ])
        return buf.getvalue()
