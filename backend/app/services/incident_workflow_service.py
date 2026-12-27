from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..core.security import Principal, Role
from ..models import EvidenceReference, Incident, InvariantEvaluation, RecoveryExecution, RootCauseCandidate, Service
from ..remediation import PolicyDecision
from .audit_service import AuditService
from .diagnostics_service import DiagnosticsService
from .notification_service import NotificationService
from .rca_service import RcaService
from .remediation_service import RemediationService
from .severity_policy import classify_incident_severity

# Module-level emergency disable flag (server-side; ADMIN toggleable; defaults safely from config).
_AUTOMATION_OVERRIDE: bool | None = None


def get_automation_enabled(default_from_cfg: bool) -> bool:
    return default_from_cfg if _AUTOMATION_OVERRIDE is None else _AUTOMATION_OVERRIDE


def set_automation_enabled(enabled: bool) -> None:
    global _AUTOMATION_OVERRIDE
    _AUTOMATION_OVERRIDE = bool(enabled)


def reset_automation_override() -> None:
    global _AUTOMATION_OVERRIDE
    _AUTOMATION_OVERRIDE = None


class IncidentWorkflowService:
    """Thin coordinator connecting Detect -> Immediate Notify -> RCA -> Active Diagnostics
    -> Severity/Risk Decision -> Eligible Low-Risk SIMULATION_ONLY Auto-Run -> Verify / Escalate -> Audit.

    - Reuses ALL existing services (zero duplicate logic).
    - Immediate HIGH/CRITICAL notification is persisted BEFORE running RCA.
    - Simulation ALWAYS keeps resolves_real_incident=False and never closes a real incident.
    """

    def __init__(
        self,
        db: Session,
        *,
        notifications: NotificationService,
        rca_service: RcaService,
        diagnostics_service: DiagnosticsService | None = None,
        remediation_service: RemediationService,
        auto_low_risk_enabled: bool = False,
        standing_approved_actions: frozenset[str] = frozenset(),
    ) -> None:
        self.db = db
        self.notifications = notifications
        self.rca_service = rca_service
        self.diagnostics_service = diagnostics_service
        self.remediation_service = remediation_service
        self.auto_low_risk_enabled = auto_low_risk_enabled
        self.standing_approved_actions = standing_approved_actions
        self.audit = AuditService(db)

    def orchestrate(
        self,
        incident_id: int,
        *,
        principal: Principal,
        run_diagnostics_if_uncertain: bool = True,
        max_hops: int = 2,
        simulation_scenario: str = "SIMULATED_SUCCESS",
        service_down: bool = False,
        affected_services_count: int = 1,
        audit_available: bool = True,
    ) -> dict[str, Any]:
        inc = self.db.query(Incident).filter(Incident.incident_id == incident_id).first()
        if inc is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")

        svc_row = (
            self.db.query(Service).filter(Service.service_id == inc.primary_service_id).first()
            if inc.primary_service_id is not None
            else None
        )
        svc_name = svc_row.name if svc_row else "unknown-service"
        svc_crit = svc_row.criticality_tier if svc_row else "MEDIUM"

        inv_fails = (
            self.db.query(InvariantEvaluation)
            .filter(InvariantEvaluation.incident_id == incident_id, InvariantEvaluation.status == "FAILED")
            .all()
        )
        ev_refs = [
            f"{e.source_type}:{e.external_ref or e.evidence_id}"
            for e in self.db.query(EvidenceReference)
            .filter(EvidenceReference.incident_id == incident_id)
            .order_by(desc(EvidenceReference.observed_at))
            .limit(8)
            .all()
        ]
        duration_min = max(
            0.0,
            (datetime.now(timezone.utc).replace(tzinfo=None) - inc.started_at).total_seconds() / 60.0,
        ) if inc.started_at else 0.0

        # 1. Server-side impact severity classification (separate from action recovery risk!)
        sev = classify_incident_severity(
            service_name=svc_name,
            service_criticality=svc_crit,
            title=inc.title or "",
            description=inc.description or "",
            affected_services_count=affected_services_count,
            duration_minutes=duration_min,
            service_down=service_down or "unavailable" in (inc.title or "").lower(),
            has_behavioral_violation=bool(inv_fails),
            behavioral_codes=tuple(x.invariant_code for x in inv_fails),
        )
        prev_sev = inc.severity
        if sev.severity != prev_sev and {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}.get(sev.severity, 0) > {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}.get(prev_sev, 0):
            inc.severity = sev.severity
            self.db.commit()
            self.db.refresh(inc)

        # 2. IMMEDIATE notification BEFORE waiting for RCA on HIGH/CRITICAL or behavioral violations!
        notification_out: dict[str, Any] | None = None
        if sev.requires_immediate_notification or inv_fails:
            ev_type = "BEHAVIORAL_ALERT" if (inv_fails and not service_down) else (
                "SEVERITY_ESCALATED" if sev.severity != prev_sev else "INCIDENT_DETECTED"
            )
            notification_out = self.notifications.emit_alert(
                incident_id=incident_id,
                service_name=svc_name,
                event_type=ev_type,
                severity=inc.severity,
                title=f"{inc.severity} INCIDENT: {inc.title}",
                summary=inc.description or sev.customer_impact,
                impact_summary=sev.customer_impact,
                evidence_refs=ev_refs,
                destination_role="ADMIN",
                first_observed_at=inc.started_at,
                actor_id=principal.subject,
                actor_role=principal.role.value,
            )

        # 3. Root-Cause Analysis (reuse existing RcaService)
        rca_analysis, candidates = self.rca_service.run_analysis(
            incident_id,
            mode="ONLINE",
            max_hops=max_hops,
            principal=principal,
        )
        top_cand = candidates[0] if candidates else None
        top_cause_cat = top_cand.cause_category if top_cand else "UNKNOWN_CAUSE"
        expl = rca_analysis.explanation_json or {}
        norm_entropy = float(expl.get("normalized_entropy")) if expl.get("normalized_entropy") is not None else 0.85
        norm_entropy = max(0.0, min(1.0, norm_entropy))
        if top_cand is not None and top_cand.evidence_coverage is not None:
            ev_cov = float(top_cand.evidence_coverage)
        else:
            ev_cov = 0.6 if rca_analysis.analysis_status != "INSUFFICIENT_EVIDENCE" else 0.1

        # 4. Active Diagnostics when uncertainty is high (reuse existing DiagnosticsService)
        diag_summary: dict[str, Any] | None = None
        if run_diagnostics_if_uncertain and self.diagnostics_service is not None and norm_entropy >= 0.65:
            try:
                sess, execs = self.diagnostics_service.run_session(
                    incident_id,
                    strategy="IG_OVER_COST",
                    max_probes=2,
                    max_cost_budget=5.0,
                    principal=principal,
                )
                norm_entropy = min(1.0, float(sess.final_entropy_bits) / 4.5)
                diag_summary = {
                    "session_id": sess.session_id,
                    "status": sess.status,
                    "probes_executed": len(execs),
                    "stopping_reason": sess.stopping_reason,
                }
            except Exception as exc:
                diag_summary = {"status": "SKIPPED", "reason": type(exc).__name__}

        # 5. Recommendation & Safety Policy (reuse existing RemediationService)
        rec, apr = self.remediation_service.recommend(
            incident_id,
            target_service=svc_name,
            top_cause_category=top_cause_cat,
            evidence_coverage=ev_cov,
            normalized_entropy=norm_entropy,
            principal=principal,
        )

        # Update the existing immediate alert with enriched diagnosis/recommendation (NO duplicate!)
        if sev.requires_immediate_notification or inv_fails:
            self.notifications.emit_alert(
                incident_id=incident_id,
                service_name=svc_name,
                event_type=ev_type,
                severity=inc.severity,
                title=f"{inc.severity} INCIDENT: {inc.title}",
                summary=inc.description or sev.customer_impact,
                impact_summary=sev.customer_impact,
                suspected_cause=top_cause_cat,
                recommended_action=rec.action_code,
                recovery_risk=rec.risk_level,
                approval_required=bool(apr is not None),
                approval_id=apr.approval_id if apr is not None else None,
                evidence_refs=ev_refs,
                destination_role="ADMIN",
                first_observed_at=inc.started_at,
                actor_id=principal.subject,
                actor_role=principal.role.value,
                send_email_if_major=False,
            )

        # 6. Controlled Low-Risk Auto-Simulation Decision (NEVER closes real incidents!)
        auto_sim_decision = "SKIPPED"
        exec_out: dict[str, Any] | None = None
        ver_out: dict[str, Any] | None = None

        automation_on = get_automation_enabled(self.auto_low_risk_enabled)
        eligible_low_risk = (
            automation_on
            and audit_available
            and inc.severity == "LOW"
            and rec.risk_level == "LOW"
            and not rec.approval_required
            and not inv_fails
            and rec.policy_decision == PolicyDecision.ALLOWED_FOR_SIMULATION.value
            and rec.action_code in self.standing_approved_actions
            and rec.target_service_name not in ("mysql-db", "payment-service")
        )

        if not automation_on:
            auto_sim_decision = "BLOCKED_AUTOMATION_DISABLED"
        elif not audit_available:
            auto_sim_decision = "BLOCKED_AUDIT_UNAVAILABLE"
        elif rec.approval_required or apr is not None:
            auto_sim_decision = "WAITING_HUMAN_APPROVAL"
        elif rec.action_code not in self.standing_approved_actions:
            auto_sim_decision = "BLOCKED_NO_STANDING_APPROVAL"
        elif inc.severity != "LOW" or rec.risk_level != "LOW":
            auto_sim_decision = "BLOCKED_RISK_OR_SEVERITY_FLOOR"
        elif inv_fails or rec.target_service_name in ("mysql-db", "payment-service"):
            auto_sim_decision = "BLOCKED_SAFETY_FLOOR"
        elif eligible_low_risk:
            auto_sim_decision = "EXECUTED_SIMULATION_ONLY"
            exec_row, ver_row = self.remediation_service.simulate(
                rec.action_id,
                scenario=simulation_scenario,
                idempotency_key=f"AUTO-SIM-{inc.incident_id}-{rec.action_id}-{simulation_scenario}",
                principal=Principal(subject="aura-ops-workflow", role=Role.SYSTEM_AGENT),
            )
            exec_out = {
                "rec_execution_id": exec_row.rec_execution_id,
                "execution_uid": exec_row.execution_uid,
                "execution_mode": exec_row.execution_mode,
                "status": exec_row.status,
                "rollback_outcome": exec_row.rollback_outcome,
                "resolves_real_incident": False,
            }
            ver_out = {
                "status": ver_row.status,
                "observation_kind": ver_row.observation_kind,
                "summary": ver_row.summary,
            }
            if ver_row.status in ("VERIFIED_FAILURE", "INCONCLUSIVE", "PARTIAL_RECOVERY"):
                self.notifications.emit_alert(
                    incident_id=incident_id,
                    service_name=svc_name,
                    event_type="RECOVERY_FAILED",
                    severity="HIGH" if inc.severity == "LOW" else inc.severity,
                    title=f"Recovery verification {ver_row.status} on {svc_name}",
                    summary=f"{ver_row.summary} Further automated attempts halted and escalated to operator.",
                    impact_summary=sev.customer_impact,
                    suspected_cause=top_cause_cat,
                    recommended_action="ESCALATE_TO_OPERATOR",
                    recovery_risk=rec.risk_level,
                    destination_role="ADMIN",
                    first_observed_at=inc.started_at,
                )

        # Ensure audit record reflects full orchestration step honestly
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="INCIDENT_WORKFLOW_ORCHESTRATED",
            entity_type="incident",
            entity_id=str(incident_id),
            outcome="SIM_ONLY" if eligible_low_risk else auto_sim_decision[:16],
            incident_id=incident_id,
            metadata={
                "severity": inc.severity,
                "impact_score": sev.impact_score,
                "top_cause": top_cause_cat,
                "recommended_action": rec.action_code,
                "recovery_risk": rec.risk_level,
                "auto_sim_decision": auto_sim_decision,
                "resolves_real_incident": False,
                "approval_id": apr.approval_id if apr else None,
            },
        )
        self.db.commit()

        return {
            "incident_id": incident_id,
            "service_name": svc_name,
            "execution_mode": "SIMULATION_ONLY",
            "resolves_real_incident": False,
            "severity_classification": {
                "severity": sev.severity,
                "impact_score": sev.impact_score,
                "customer_impact": sev.customer_impact,
                "reasons": list(sev.reasons),
                "requires_immediate_notification": sev.requires_immediate_notification,
                "requires_human_approval_floor": sev.requires_human_approval_floor,
                "provenance": sev.provenance,
            },
            "notification": notification_out,
            "rca": {
                "analysis_id": rca_analysis.analysis_id,
                "iteration_no": rca_analysis.iteration_no,
                "analysis_status": rca_analysis.analysis_status,
                "top_cause_category": top_cause_cat,
                "normalized_entropy": round(norm_entropy, 4),
            },
            "diagnostics": diag_summary,
            "recommendation": {
                "action_id": rec.action_id,
                "recommendation_uid": rec.recommendation_uid,
                "action_code": rec.action_code,
                "risk_level": rec.risk_level,
                "policy_decision": rec.policy_decision,
                "approval_required": bool(rec.approval_required),
                "approval_id": apr.approval_id if apr else None,
            },
            "auto_simulation_decision": auto_sim_decision,
            "execution": exec_out,
            "verification": ver_out,
        }
