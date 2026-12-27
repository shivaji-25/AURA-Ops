from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..core.security import Principal, Role
from ..models import (
    DiagnosticSession,
    Incident,
    InvariantEvaluation,
    RcaAnalysis,
    RecoveryApproval,
    RecoveryExecution,
    RecoveryVerification,
    RemediationAction,
    RootCauseCandidate,
    Service,
)
from ..rca.dependency_graph import ServiceDependencyGraph
from ..remediation import (
    ApprovalStatus,
    PolicyDecision,
    RecommendationContext,
    RecoveryActionRegistry,
    SimulationScenario,
    analyze_blast_radius,
    assess_risk,
    check_separation_of_duties,
    compute_binding_hash,
    evaluate_rollback_or_escalation,
    evaluate_safety_policy,
    is_approval_usable,
    recommend_recovery,
    run_simulation,
    verify_simulated_recovery,
)
from .audit_service import AuditService


def _compact_outcome(raw: str) -> str:
    """Keep audit_events.outcome within VARCHAR(16); full value always stored in metadata."""
    return raw if len(raw) <= 16 else raw[:16]


class RemediationService:
    """Orchestrates SIMULATION_ONLY remediation recommendations, approvals, execution & verification."""

    def __init__(
        self,
        db: Session,
        *,
        registry: RecoveryActionRegistry | None = None,
        graph: ServiceDependencyGraph | None = None,
    ) -> None:
        self.db = db
        self.registry = registry or RecoveryActionRegistry()
        self.graph = graph or ServiceDependencyGraph()
        self.audit = AuditService(db)

    def list_actions(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for a in self.registry.list_all():
            d = asdict(a)
            d["execution_mode"] = a.execution_mode.value
            d["reversibility"] = a.reversibility.value
            d["applicable_categories"] = list(a.applicable_categories)
            d["applicable_service_types"] = list(a.applicable_service_types)
            d["verification_criteria"] = list(a.verification_criteria)
            out.append(d)
        return out

    def recommend(
        self,
        incident_id: int,
        *,
        target_service: str | None = None,
        top_cause_category: str | None = None,
        evidence_coverage: float | None = None,
        normalized_entropy: float | None = None,
        approval_ttl_minutes: int = 30,
        principal: Principal,
    ) -> tuple[RemediationAction, RecoveryApproval | None]:
        inc = self.db.query(Incident).filter(Incident.incident_id == incident_id).first()
        if inc is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")

        svc_name = target_service
        svc_crit = "MEDIUM"
        if inc.primary_service_id is not None:
            svc_row = self.db.query(Service).filter(Service.service_id == inc.primary_service_id).first()
            if svc_row is not None:
                svc_name = svc_name or svc_row.name
                svc_crit = svc_row.criticality_tier
        svc_name = svc_name or "unknown-service"

        rca = (
            self.db.query(RcaAnalysis)
            .filter(RcaAnalysis.incident_id == incident_id)
            .order_by(desc(RcaAnalysis.iteration_no))
            .first()
        )
        top_cat = top_cause_category or "UNKNOWN_CAUSE"
        ev_cov = evidence_coverage if evidence_coverage is not None else 0.0
        if rca is not None and top_cause_category is None:
            top_cand = (
                self.db.query(RootCauseCandidate)
                .filter(RootCauseCandidate.analysis_ref_id == rca.id)
                .order_by(RootCauseCandidate.rank_position)
                .first()
            )
            if top_cand is not None:
                top_cat = top_cand.cause_code
            if evidence_coverage is None:
                ev_cov = 0.6 if rca.analysis_status != "INSUFFICIENT_EVIDENCE" else 0.1

        diag = (
            self.db.query(DiagnosticSession)
            .filter(DiagnosticSession.incident_id == incident_id)
            .order_by(desc(DiagnosticSession.started_at))
            .first()
        )
        norm_h = normalized_entropy if normalized_entropy is not None else (0.85 if diag is None else min(1.0, float(diag.final_entropy_bits) / 4.5))

        inv_fails = (
            self.db.query(InvariantEvaluation)
            .filter(InvariantEvaluation.incident_id == incident_id, InvariantEvaluation.status == "FAILED")
            .all()
        )
        prior_fails = (
            self.db.query(RecoveryExecution)
            .filter(RecoveryExecution.incident_id == incident_id, RecoveryExecution.status != "SIMULATED_COMPLETED")
            .count()
        )

        ctx = RecommendationContext(
            incident_id=incident_id,
            target_service=svc_name,
            service_criticality=svc_crit,
            top_cause_category=top_cat,
            rca_analysis_id=rca.analysis_id if rca else None,
            evidence_coverage=ev_cov,
            normalized_entropy=norm_h,
            has_behavioral_violation=bool(inv_fails),
            behavioral_invariant_codes=tuple(x.invariant_code for x in inv_fails),
            supporting_evidence_refs=tuple(x.evaluation_uid for x in inv_fails),
            prior_failed_attempts=prior_fails,
            authorized_role=True,
            retry_budget_available=prior_fails < 3,
        )
        rec = recommend_recovery(ctx, registry=self.registry, graph=self.graph)
        binding = compute_binding_hash(
            recommendation_uid=rec.recommendation_uid,
            target_service=rec.target_service,
            action_code=rec.action_code,
            rca_analysis_id=rec.rca_analysis_id,
            policy_version=rec.policy.policy_version,
        )
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        row = RemediationAction(
            recommendation_uid=rec.recommendation_uid,
            incident_id=incident_id,
            rca_analysis_id=rec.rca_analysis_id,
            action_code=rec.action_code,
            target_service_name=rec.target_service,
            execution_mode="SIMULATION_ONLY",
            status=rec.status,
            risk_level=rec.risk.risk_level,
            risk_score=Decimal(str(rec.risk.risk_score)),
            risk_factors_json=rec.risk.factors,
            blast_radius_status=rec.blast_radius.status,
            blast_radius_json={
                "upstream": list(rec.blast_radius.upstream_services),
                "downstream": list(rec.blast_radius.downstream_services),
                "affected_count": rec.blast_radius.affected_count,
                "progressive_stages": list(rec.blast_radius.progressive_stages),
                "note": rec.blast_radius.note,
            },
            policy_decision=rec.policy.decision.value,
            policy_version=rec.policy.policy_version,
            policy_reason=rec.policy.reason,
            approval_required=rec.approval_required,
            explanation=rec.explanation,
            supporting_evidence_json=list(rec.supporting_evidence_refs),
            required_additional_evidence_json=list(rec.required_additional_evidence),
            binding_hash=binding,
            created_by=principal.subject,
            created_at=now_naive,
        )
        self.db.add(row)
        self.db.flush()

        approval: RecoveryApproval | None = None
        if rec.approval_required and rec.policy.decision in (PolicyDecision.APPROVAL_REQUIRED, PolicyDecision.ESCALATION_REQUIRED):
            approval = RecoveryApproval(
                approval_uid=f"APR-{uuid.uuid4().hex[:12].upper()}",
                action_id=row.action_id,
                incident_id=incident_id,
                status=ApprovalStatus.PENDING.value,
                binding_hash=binding,
                policy_version=rec.policy.policy_version,
                requested_by=principal.subject,
                expires_at=now_naive + timedelta(minutes=approval_ttl_minutes),
                created_at=now_naive,
            )
            self.db.add(approval)
            self.db.flush()

        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="REMEDIATION_RECOMMENDED",
            entity_type="remediation_action",
            entity_id=row.recommendation_uid,
            outcome=_compact_outcome(row.policy_decision),
            incident_id=incident_id,
            metadata={"action_code": row.action_code, "risk_level": row.risk_level, "full_decision": row.policy_decision},
        )
        self.db.commit()
        self.db.refresh(row)
        if approval is not None:
            self.db.refresh(approval)
        return row, approval

    def decide_approval(
        self,
        approval_id: int,
        *,
        approve: bool,
        rationale: str,
        principal: Principal,
    ) -> RecoveryApproval:
        if principal.role != Role.APPROVER:
            raise HTTPException(status_code=403, detail="Only APPROVER can decide approvals.")

        apr = (
            self.db.query(RecoveryApproval)
            .filter(RecoveryApproval.approval_id == approval_id)
            .with_for_update()
            .first()
        )
        if apr is None:
            raise HTTPException(status_code=404, detail=f"Approval {approval_id} not found.")
        if apr.status != ApprovalStatus.PENDING.value:
            raise HTTPException(status_code=409, detail=f"Approval already in terminal state '{apr.status}'.")

        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        if now_naive >= apr.expires_at:
            apr.status = ApprovalStatus.EXPIRED.value
            self.db.commit()
            raise HTTPException(status_code=409, detail="Approval has expired.")

        action = self.db.query(RemediationAction).filter(RemediationAction.action_id == apr.action_id).first()
        if approve and action is not None:
            ok_sod, sod_msg = check_separation_of_duties(
                requested_by=apr.requested_by,
                decided_by=principal.subject,
                risk_level=action.risk_level,
            )
            if not ok_sod:
                raise HTTPException(status_code=403, detail=sod_msg)

        apr.status = ApprovalStatus.APPROVED.value if approve else ApprovalStatus.REJECTED.value
        apr.decided_by = principal.subject
        apr.rationale = rationale
        apr.decided_at = now_naive

        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="APPROVAL_DECIDED",
            entity_type="recovery_approval",
            entity_id=apr.approval_uid,
            outcome=apr.status,
            incident_id=apr.incident_id,
            metadata={"action_id": apr.action_id},
        )
        self.db.commit()
        self.db.refresh(apr)
        return apr

    def request_further_investigation(
        self,
        approval_id: int,
        *,
        rationale: str,
        principal: Principal,
    ) -> RecoveryApproval:
        """Decline premature approval and return incident to INVESTIGATING status."""
        if principal.role != Role.APPROVER:
            raise HTTPException(status_code=403, detail="Only APPROVER can request investigation.")
        apr = (
            self.db.query(RecoveryApproval)
            .filter(RecoveryApproval.approval_id == approval_id)
            .with_for_update()
            .first()
        )
        if apr is None:
            raise HTTPException(status_code=404, detail=f"Approval {approval_id} not found.")
        if apr.status != ApprovalStatus.PENDING.value:
            raise HTTPException(status_code=409, detail=f"Approval already in terminal state '{apr.status}'.")

        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        apr.status = ApprovalStatus.REJECTED.value
        apr.decided_by = principal.subject
        apr.rationale = f"[INVESTIGATION_REQUESTED] {rationale}"
        apr.decided_at = now_naive

        inc = self.db.query(Incident).filter(Incident.incident_id == apr.incident_id).first()
        if inc is not None and inc.status in ("OPEN", "AWAITING_APPROVAL"):
            inc.status = "INVESTIGATING"
            inc.updated_at = now_naive

        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="APPROVAL_INVESTIGATION_REQUESTED",
            entity_type="recovery_approval",
            entity_id=apr.approval_uid,
            outcome="INVESTIGATING",
            incident_id=apr.incident_id,
            metadata={"action_id": apr.action_id, "rationale": rationale},
        )
        self.db.commit()
        self.db.refresh(apr)
        return apr

    def simulate(
        self,
        action_id: int,
        *,
        scenario: str = "SIMULATED_SUCCESS",
        idempotency_key: str | None = None,
        simulate_rollback_failure: bool = False,
        principal: Principal,
    ) -> tuple[RecoveryExecution, RecoveryVerification]:
        if principal.role not in (Role.OPERATOR, Role.SYSTEM_AGENT):
            raise HTTPException(status_code=403, detail="Only OPERATOR or AURA-Ops Engine can run simulation.")
        action = self.db.query(RemediationAction).filter(RemediationAction.action_id == action_id).first()
        if action is None:
            raise HTTPException(status_code=404, detail=f"Recommendation {action_id} not found.")

        idem = idempotency_key or f"SIM-IDEM-{action_id}-{scenario}"
        existing = self.db.query(RecoveryExecution).filter(RecoveryExecution.idempotency_key == idem).first()
        if existing is not None:
            ver = self.db.query(RecoveryVerification).filter(RecoveryVerification.rec_execution_id == existing.rec_execution_id).first()
            return existing, ver  # Idempotent replay protection

        action_def = self.registry.get(action.action_code)
        if action_def is None:
            raise HTTPException(status_code=400, detail="Action not in allowlisted registry.")

        apr = (
            self.db.query(RecoveryApproval)
            .filter(RecoveryApproval.action_id == action_id)
            .order_by(desc(RecoveryApproval.created_at))
            .first()
        )
        approval_valid = False
        if apr is not None:
            approval_valid, apr_reason = is_approval_usable(
                status=apr.status,
                expires_at=apr.expires_at,
                expected_binding_hash=action.binding_hash,
                actual_binding_hash=apr.binding_hash,
            )
            if action.approval_required and not approval_valid:
                raise HTTPException(status_code=403, detail=apr_reason)

        # Re-evaluate safety policy immediately before simulation (cannot bypass policy!)
        blast = analyze_blast_radius(self.graph, action.target_service_name)
        risk = assess_risk(action_def, evidence_coverage=0.6 if action.rca_analysis_id else 0.0, normalized_entropy=0.5, blast_radius_count=blast.affected_count)
        pol = evaluate_safety_policy(
            action=action_def,
            risk=risk,
            blast=blast,
            authorized_role=True,
            incident_valid=True,
            target_valid=True,
            has_rca_analysis=action.rca_analysis_id is not None,
            evidence_coverage=0.6 if action.rca_analysis_id else 0.0,
            approval_valid=approval_valid,
            cooldown_satisfied=True,
            retry_budget_available=True,
        )
        if pol.decision != PolicyDecision.ALLOWED_FOR_SIMULATION:
            raise HTTPException(status_code=403, detail=f"Policy blocked simulation ({pol.decision.value}): {pol.reason}")

        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        sim = run_simulation(
            action_code=action.action_code,
            target_service=action.target_service_name,
            scenario=SimulationScenario(scenario),
        )
        ver = verify_simulated_recovery(sim)
        rb = evaluate_rollback_or_escalation(
            action_def, ver, simulate_rollback_failure=simulate_rollback_failure
        )

        exec_row = RecoveryExecution(
            execution_uid=sim.execution_uid,
            idempotency_key=idem,
            action_id=action.action_id,
            incident_id=action.incident_id,
            execution_mode="SIMULATION_ONLY",
            scenario=sim.scenario,
            status=sim.exec_status,
            rollback_outcome=rb.outcome.value,
            duration_ms=Decimal(str(sim.duration_ms)),
            simulated_post_state_json=sim.simulated_post_state,
            result_summary=f"{sim.summary} {rb.summary}",
            executed_by=principal.subject,
            started_at=now_naive,
            finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        self.db.add(exec_row)
        self.db.flush()

        ver_row = RecoveryVerification(
            rec_execution_id=exec_row.rec_execution_id,
            status=ver.status.value,
            observation_kind=ver.observation_kind,
            health_check_passed=ver.health_check_passed,
            metrics_stable=ver.metrics_stable,
            invariants_passed=ver.invariants_passed,
            details_json=ver.details,
            summary=ver.summary,
            verified_by=principal.subject,
            verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        self.db.add(ver_row)
        self.db.flush()

        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="SIMULATION_EXECUTED",
            entity_type="recovery_execution",
            entity_id=exec_row.execution_uid,
            outcome=_compact_outcome(ver_row.status),
            incident_id=action.incident_id,
            metadata={
                "scenario": sim.scenario,
                "verification_status": ver_row.status,
                "rollback_outcome": rb.outcome.value,
                "is_real_execution": False,
            },
        )
        if ver_row.status in ("VERIFIED_FAILURE", "INCONCLUSIVE", "PARTIAL_RECOVERY"):
            from .notification_service import NotificationService

            NotificationService(self.db).emit_alert(
                incident_id=action.incident_id,
                service_name=action.target_service_name,
                event_type="RECOVERY_FAILED",
                severity="HIGH",
                title=f"Recovery verification {ver_row.status} on {action.target_service_name}",
                summary=f"{ver_row.summary} {rb.summary} Automated retries stopped; escalated for human review.",
                recommended_action="ESCALATE_TO_OPERATOR",
                recovery_risk=action.risk_level,
                approval_required=True,
                destination_role="ADMIN",
                actor_id=principal.subject,
                actor_role=principal.role.value,
                commit=False,
            )
        self.db.commit()
        self.db.refresh(exec_row)
        self.db.refresh(ver_row)
        return exec_row, ver_row
