from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from ..models import (
    Anomaly,
    BehavioralInvariant,
    Incident,
    InvariantEvaluation,
    RecoveryApproval,
    RecoveryExecution,
    RemediationAction,
    Service,
)
from .realtime_health_monitor import RealtimeHealthMonitor

_OPEN_INCIDENT_STATUSES = ("OPEN", "INVESTIGATING", "AWAITING_APPROVAL", "REMEDIATING", "VERIFYING", "ESCALATED")
_EXCLUDED_TEST_SOURCES = ("MANUAL_TEST", "SIMULATED", "FIXTURE")


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _is_operational_incident_filter():
    return (
        Incident.status.in_(_OPEN_INCIDENT_STATUSES),
        ~Incident.source.in_(_EXCLUDED_TEST_SOURCES),
        or_(Incident.created_by.is_(None), ~Incident.created_by.like("%-inttest")),
    )


def _derive_overall_health_with_reason(
    *,
    counts: dict[str, Any],
    active_critical_operational: int,
    active_critical_test_artifacts: int,
    prometheus_available: bool,
    mysql_available: bool,
) -> tuple[str, str]:
    """Derive overall system health honestly from live counts, incidents, and dependency availability."""
    if not mysql_available or not prometheus_available:
        missing = []
        if not mysql_available:
            missing.append("MySQL")
        if not prometheus_available:
            missing.append("Prometheus")
        if int(counts.get("down") or 0) > 0:
            return "CRITICAL", f"{counts.get('down')} service(s) DOWN while {', '.join(missing)} unreachable."
        return "UNKNOWN", f"Monitoring dependency unavailable ({', '.join(missing)})."
    total = int(counts.get("total") or 0)
    healthy = int(counts.get("healthy") or 0)
    down = int(counts.get("down") or 0)
    degraded = int(counts.get("degraded") or 0)
    unknown = int(counts.get("unknown") or 0)
    if total == 0 or unknown == total:
        return "UNKNOWN", "No live service health observations available."
    if down > 0:
        return "CRITICAL", f"{down} of {total} services are currently DOWN."
    if active_critical_operational > 0:
        return "CRITICAL", f"{active_critical_operational} active critical operational incident(s) require attention."
    if degraded > 0 or unknown > 0:
        return "DEGRADED", f"{degraded} degraded and {unknown} unknown service(s) of {total}."
    if healthy == total:
        if active_critical_test_artifacts > 0:
            return (
                "HEALTHY",
                f"All {total} services UP; 0 real critical incidents ({active_critical_test_artifacts} historical integration-test CRITICAL row(s) preserved and excluded).",
            )
        return "HEALTHY", f"All {total} services UP; 0 active critical operational incidents."
    return "DEGRADED", f"{healthy} of {total} services UP."


class OverviewService:
    """Lightweight SQL-aggregate and live-snapshot aggregator for Module 01 System Overview.

    Strictly avoids Loki/Tempo/range PromQL queries so KPI & activity refreshes stay fast (<50 ms).
    """

    def __init__(self, db: Session, health_monitor: RealtimeHealthMonitor) -> None:
        self.db = db
        self.health_monitor = health_monitor

    def get_summary(self, *, window_minutes: int = 15) -> dict[str, Any]:
        snap = self.health_monitor.get_snapshot()
        counts = snap["counts"]

        # True database-wide aggregate counts (never truncated by first-page pagination!)
        total_incidents = int(self.db.query(func.count(Incident.incident_id)).scalar() or 0)
        open_incidents = int(
            self.db.query(func.count(Incident.incident_id))
            .filter(Incident.status.in_(_OPEN_INCIDENT_STATUSES))
            .scalar()
            or 0
        )
        active_critical_incidents = int(
            self.db.query(func.count(Incident.incident_id))
            .filter(
                Incident.status.in_(_OPEN_INCIDENT_STATUSES),
                Incident.severity == "CRITICAL",
            )
            .scalar()
            or 0
        )
        active_operational = int(
            self.db.query(func.count(Incident.incident_id))
            .filter(*_is_operational_incident_filter())
            .scalar()
            or 0
        )
        active_critical_operational = int(
            self.db.query(func.count(Incident.incident_id))
            .filter(
                *_is_operational_incident_filter(),
                Incident.severity == "CRITICAL",
            )
            .scalar()
            or 0
        )
        active_test_artifacts = max(0, open_incidents - active_operational)
        active_critical_test_artifacts = max(0, active_critical_incidents - active_critical_operational)

        total_anomalies = int(self.db.query(func.count(Anomaly.anomaly_id)).scalar() or 0)
        active_anomalies = int(
            self.db.query(func.count(Anomaly.anomaly_id))
            .filter(Anomaly.status == "ACTIVE")
            .scalar()
            or 0
        )
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=window_minutes)).replace(tzinfo=None)
        anomalies_in_window = int(
            self.db.query(func.count(Anomaly.anomaly_id))
            .filter(Anomaly.detected_at >= cutoff)
            .scalar()
            or 0
        )

        pending_approvals = int(
            self.db.query(func.count(RecoveryApproval.approval_id))
            .filter(RecoveryApproval.status == "PENDING")
            .scalar()
            or 0
        )
        simulated_recoveries = int(
            self.db.query(func.count(RecoveryExecution.rec_execution_id)).scalar() or 0
        )

        # Behavioral invariant coverage summary (preserved for API compatibility)
        total_invariants = int(
            self.db.query(func.count(BehavioralInvariant.invariant_id)).scalar() or 0
        )
        sub = (
            self.db.query(
                InvariantEvaluation.invariant_code,
                func.max(InvariantEvaluation.evaluation_id).label("max_id"),
            )
            .group_by(InvariantEvaluation.invariant_code)
            .subquery()
        )
        latest_evals = (
            self.db.query(InvariantEvaluation.status)
            .join(sub, InvariantEvaluation.evaluation_id == sub.c.max_id)
            .all()
        )
        passed = sum(1 for (st,) in latest_evals if st == "PASSED")
        failed = sum(1 for (st,) in latest_evals if st == "FAILED")
        insufficient = sum(1 for (st,) in latest_evals if st == "INSUFFICIENT_EVIDENCE")
        conclusive = passed + failed
        coverage_pct = round((conclusive / total_invariants) * 100.0, 2) if total_invariants > 0 else 0.0

        overall_health, overall_health_reason = _derive_overall_health_with_reason(
            counts=counts,
            active_critical_operational=active_critical_operational,
            active_critical_test_artifacts=active_critical_test_artifacts,
            prometheus_available=bool(snap["prometheus_available"]),
            mysql_available=bool(snap["mysql_available"]),
        )

        return {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "overall_health": overall_health,
            "overall_health_reason": overall_health_reason,
            "window_minutes": window_minutes,
            "services": counts,
            "incidents": {
                "total": total_incidents,
                "active": open_incidents,
                "active_critical": active_critical_incidents,
                "active_operational": active_operational,
                "active_critical_operational": active_critical_operational,
                "active_test_artifacts": active_test_artifacts,
                "active_critical_test_artifacts": active_critical_test_artifacts,
            },
            "anomalies": {
                "total": total_anomalies,
                "active": active_anomalies,
                "in_window": anomalies_in_window,
                "window_minutes": window_minutes,
            },
            "invariants": {
                "total_registered": total_invariants,
                "passed": passed,
                "failed": failed,
                "insufficient_evidence": insufficient,
                "live_conclusive_count": conclusive,
                "conclusive_coverage_pct": coverage_pct,
            },
            "approvals": {
                "pending": pending_approvals,
            },
            "remediation": {
                "mode": "SIMULATION_ONLY",
                "simulated_executions": simulated_recoveries,
            },
            "dependencies": snap["dependencies"],
            "prometheus_available": snap["prometheus_available"],
            "mysql_available": snap["mysql_available"],
            "snapshot_at": snap["snapshot_at"],
        }

    def get_activity(self, *, limit: int = 8) -> dict[str, Any]:
        svc_names = {
            sid: name
            for sid, name in self.db.query(Service.service_id, Service.name).all()
        }

        # Top active operational incidents prioritized by CRITICAL severity first
        sev_rank = case(
            (Incident.severity == "CRITICAL", 0),
            (Incident.severity == "HIGH", 1),
            (Incident.severity == "MEDIUM", 2),
            else_=3,
        )
        active_inc_rows = (
            self.db.query(Incident)
            .filter(*_is_operational_incident_filter())
            .order_by(sev_rank.asc(), Incident.started_at.desc(), Incident.incident_id.desc())
            .limit(5)
            .all()
        )
        active_incidents = [
            {
                "incident_id": i.incident_id,
                "incident_key": i.incident_key,
                "title": i.title,
                "service_id": i.primary_service_id,
                "service_name": svc_names.get(i.primary_service_id) if i.primary_service_id else None,
                "severity": i.severity,
                "status": i.status,
                "source": i.source,
                "started_at": _iso(i.started_at),
                "resolved_at": _iso(i.resolved_at),
            }
            for i in active_inc_rows
        ]

        inc_rows = (
            self.db.query(Incident)
            .order_by(Incident.started_at.desc(), Incident.incident_id.desc())
            .limit(limit)
            .all()
        )
        recent_incidents = [
            {
                "incident_id": i.incident_id,
                "incident_key": i.incident_key,
                "title": i.title,
                "service_id": i.primary_service_id,
                "service_name": svc_names.get(i.primary_service_id) if i.primary_service_id else None,
                "severity": i.severity,
                "status": i.status,
                "source": i.source,
                "started_at": _iso(i.started_at),
                "resolved_at": _iso(i.resolved_at),
            }
            for i in inc_rows
        ]

        anom_rows = (
            self.db.query(Anomaly)
            .order_by(Anomaly.detected_at.desc(), Anomaly.anomaly_id.desc())
            .limit(limit)
            .all()
        )
        recent_anomalies = [
            {
                "anomaly_id": a.anomaly_id,
                "service_id": a.service_id,
                "service_name": svc_names.get(a.service_id) if a.service_id else None,
                "metric_or_event_key": a.metric_or_event_key,
                "signal_type": a.signal_type,
                "detector_name": a.detector_name,
                "observed_value": float(a.observed_value) if a.observed_value is not None else None,
                "baseline_value": float(a.baseline_value) if a.baseline_value is not None else None,
                "severity": a.severity,
                "status": a.status,
                "anomaly_score": float(a.anomaly_score) if a.anomaly_score is not None else None,
                "detected_at": _iso(a.detected_at),
            }
            for a in anom_rows
        ]

        apr_rows = (
            self.db.query(RecoveryApproval, RemediationAction)
            .join(RemediationAction, RecoveryApproval.action_id == RemediationAction.action_id)
            .filter(RecoveryApproval.status == "PENDING")
            .order_by(RecoveryApproval.created_at.desc(), RecoveryApproval.approval_id.desc())
            .limit(min(limit, 10))
            .all()
        )
        pending_approvals = [
            {
                "approval_id": ap.approval_id,
                "approval_uid": ap.approval_uid,
                "incident_id": ap.incident_id,
                "action_id": ap.action_id,
                "recommendation_uid": act.recommendation_uid,
                "action_code": act.action_code,
                "target_service": act.target_service_name,
                "risk_level": act.risk_level,
                "status": ap.status,
                "created_at": _iso(ap.created_at),
                "expires_at": _iso(ap.expires_at),
            }
            for ap, act in apr_rows
        ]

        open_inc_total = int(
            self.db.query(func.count(Incident.incident_id))
            .filter(Incident.status.in_(_OPEN_INCIDENT_STATUSES))
            .scalar()
            or 0
        )
        pending_apr_total = int(
            self.db.query(func.count(RecoveryApproval.approval_id))
            .filter(RecoveryApproval.status == "PENDING")
            .scalar()
            or 0
        )

        return {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "active_incidents": active_incidents,
            "recent_incidents": recent_incidents,
            "recent_anomalies": recent_anomalies,
            "pending_approvals": pending_approvals,
            "totals": {
                "open_incidents": open_inc_total,
                "pending_approvals": pending_apr_total,
            },
        }
