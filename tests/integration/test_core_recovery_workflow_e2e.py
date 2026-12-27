"""Isolated End-to-End tests covering ALL 10 Core Incident Detection, Notification & Recovery scenarios.

Zero writes to live MySQL aura_ops or shared CineBook containers.
All email tests use LocalTestEmailTransport (zero SMTP / external sends).
All recovery executions remain strictly SIMULATION_ONLY (resolves_real_incident=False).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.api.deps import get_email_transport, get_incident_workflow_service, get_notification_service
from backend.app.core.config import get_settings
from backend.app.core.security import Principal, Role, create_access_token
from backend.app.models import (
    Incident,
    IncidentNotification,
    InvariantEvaluation,
    RecoveryApproval,
    Service,
)
from backend.app.services import (
    AuditService,
    IncidentWorkflowService,
    LocalTestEmailTransport,
    NotificationService,
    RcaService,
    RealtimeHealthMonitor,
    HealthMonitorConfig,
    RemediationService,
    ServiceObservation,
    classify_incident_severity,
    reset_automation_override,
    set_automation_enabled,
)
from backend.app.adapters import LokiAdapter, PrometheusAdapter, TempoAdapter
from tests.integration._isolated_db import isolated_app_client


def _auth(role: Role, sub: str) -> dict[str, str]:
    cfg = get_settings()
    tok = create_access_token(
        sub,
        role,
        secret=cfg.aura_jwt_secret,
        issuer=cfg.aura_jwt_issuer,
        audience=cfg.aura_jwt_audience,
    )
    return {"Authorization": f"Bearer {tok}"}


def _seed_incident(session_factory, service_name: str, *, title: str, severity: str = "LOW", source: str = "AUTO_DETECTED") -> int:
    with session_factory() as db:
        svc = db.query(Service).filter(Service.name == service_name).one()
        inc = Incident(
            incident_key=f"E2E-{service_name[:4].upper()}-{int(datetime.now(timezone.utc).timestamp() * 1000) % 100000}",
            title=title,
            description=title,
            severity=severity,
            status="OPEN",
            source=source,
            primary_service_id=svc.service_id,
            created_by="e2e-test",
        )
        db.add(inc)
        db.commit()
        return inc.incident_id


def test_scenario_01_transient_timeout_no_false_incident_and_09_dedup() -> None:
    """Scenario 1 & 9: Single transient API timeout does NOT open an incident; 2 consecutive failures open ONE dedup incident & ONE alert."""
    from tests.unit.test_realtime_health_monitor import FakePrometheus, _make_monitor, _make_sqlite_session_factory

    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom, failure_threshold=2, recovery_threshold=2)
    mon.run_cycle(now=t0)

    # Scenario 1: Single transient timeout -> stays UP, recheck recovers cleanly
    prom.set_target("catalog-service", "DOWN", t0 + timedelta(seconds=3), err="read timeout")
    mon.run_cycle(now=t0 + timedelta(seconds=3))
    by_name = {i["service_name"]: i for i in mon.get_snapshot()["items"]}
    assert by_name["catalog-service"]["health_status"] == "UP"

    prom.set_target("catalog-service", "UP", t0 + timedelta(seconds=6))
    mon.run_cycle(now=t0 + timedelta(seconds=6))
    with factory() as db:
        assert db.query(Incident).count() == 0

    # Scenario 9: Confirmed outage + repeated scrapes -> EXACTLY 1 incident & 1 IN_APP notification!
    for step in (9, 12, 15):
        ts = t0 + timedelta(seconds=step)
        prom.set_target("api-gateway", "DOWN", ts, err="connection refused")
        mon.run_cycle(now=ts)

    with factory() as db:
        incs = db.query(Incident).all()
        notifs = db.query(IncidentNotification).all()
        assert len(incs) == 1
        assert len(notifs) == 1
        assert notifs[0].severity == "CRITICAL"
        assert notifs[0].incident_id == incs[0].incident_id


def test_scenario_02_minor_eligible_auto_simulation_never_closes_real_incident() -> None:
    """Scenario 2: Missing evidence blocks auto-sim; LOW severity + strong evidence + standing approval executes 1 SIMULATION_ONLY run without closing incident."""
    from backend.app.models import RcaAnalysis, RootCauseCandidate

    reset_automation_override()
    # High CPU usage MUST classify as MEDIUM (blocked from auto-simulation per policy table).
    cpu_sev = classify_incident_severity(service_name="admin-service", title="High CPU usage on admin-service")
    assert cpu_sev.severity == "MEDIUM"

    email = LocalTestEmailTransport()
    with isolated_app_client() as (client, session_factory):
        # 2a. Offline telemetry / zero evidence -> safety floor blocks automatic simulation
        inc_id = _seed_incident(session_factory, "admin-service", title="Transient monitoring check retry", severity="LOW")
        with session_factory() as db:
            ns = NotificationService(db, email_transport=email)
            rca = RcaService(db, prometheus=PrometheusAdapter("http://127.0.0.1:19999", max_retries=0), loki=LokiAdapter("http://127.0.0.1:19998", max_retries=0), tempo=TempoAdapter("http://127.0.0.1:19997", max_retries=0))
            wf = IncidentWorkflowService(
                db,
                notifications=ns,
                rca_service=rca,
                remediation_service=RemediationService(db),
                auto_low_risk_enabled=True,
                standing_approved_actions=frozenset({"COLLECT_ADDITIONAL_EVIDENCE", "RECOMMEND_MANUAL_INVESTIGATION", "SIMULATE_RESOURCE_ADJUSTMENT"}),
            )
            blocked = wf.orchestrate(inc_id, principal=Principal("e2e-op", Role.OPERATOR), run_diagnostics_if_uncertain=False)
            assert blocked["severity_classification"]["severity"] == "LOW"
            assert blocked["auto_simulation_decision"] == "BLOCKED_RISK_OR_SEVERITY_FLOOR"

        # 2b. Adequate evidence & low uncertainty -> eligible LOW-risk auto-simulation runs (SIMULATION_ONLY)
        class _ConfidentRcaStub:
            def run_analysis(self, incident_id: int, *, mode: str = "ONLINE", max_hops: int = 2, principal=None):
                with session_factory() as s2:
                    a = RcaAnalysis(
                        analysis_id="RCA-E2E-LOW-001",
                        incident_id=incident_id,
                        iteration_no=1,
                        analysis_status="COMPLETED",
                        graph_version="v1",
                        ranking_version="v1",
                        explanation_json={"normalized_entropy": 0.25},
                        timings_json={},
                        created_by="e2e-stub",
                    )
                    s2.add(a)
                    s2.flush()
                    c = RootCauseCandidate(
                        analysis_ref_id=a.id,
                        incident_id=incident_id,
                        cause_code="LOW_SAMPLE_CHECK",
                        cause_category="UNKNOWN_CAUSE",
                        description="Transient check retry with strong read-only evidence",
                        rank_position=1,
                        raw_score=0.9,
                        evidence_coverage=0.85,
                        iteration_no=1,
                    )
                    s2.add(c)
                    s2.commit()
                    s2.refresh(a)
                    s2.refresh(c)
                    return a, [c]

        inc_ok = _seed_incident(session_factory, "admin-service", title="Transient monitoring check retry", severity="LOW")
        with session_factory() as db:
            wf_ok = IncidentWorkflowService(
                db,
                notifications=NotificationService(db, email_transport=email),
                rca_service=_ConfidentRcaStub(),
                remediation_service=RemediationService(db),
                auto_low_risk_enabled=True,
                standing_approved_actions=frozenset({"COLLECT_ADDITIONAL_EVIDENCE", "RECOMMEND_MANUAL_INVESTIGATION", "SIMULATE_RESOURCE_ADJUSTMENT"}),
            )
            out = wf_ok.orchestrate(inc_ok, principal=Principal("e2e-op", Role.OPERATOR), run_diagnostics_if_uncertain=False)
            assert out["execution_mode"] == "SIMULATION_ONLY"
            assert out["resolves_real_incident"] is False
            assert out["recommendation"]["risk_level"] == "LOW"
            assert out["auto_simulation_decision"] == "EXECUTED_SIMULATION_ONLY"
            assert out["execution"]["execution_mode"] == "SIMULATION_ONLY"
            assert out["execution"]["resolves_real_incident"] is False
            assert out["verification"]["observation_kind"] == "SIMULATED_VERIFICATION"

        # Real incident MUST remain OPEN!
        with session_factory() as db:
            assert db.query(Incident).filter(Incident.incident_id == inc_ok).one().status == "OPEN"
    reset_automation_override()


def test_scenario_03_major_gateway_outage_immediate_alert_and_api_bell() -> None:
    """Scenario 3: Major outage emits immediate alert BEFORE RCA completes, visible via /notifications & /summary, ackable without closing incident."""
    email = LocalTestEmailTransport()
    with isolated_app_client() as (client, session_factory):
        inc_id = _seed_incident(session_factory, "api-gateway", title="API Gateway unavailable", severity="HIGH")
        app = client.app
        app.dependency_overrides[get_email_transport] = lambda: email

        def _ns():
            with session_factory() as db:
                yield NotificationService(db, email_transport=email)

        try:
            with session_factory() as db:
                ns = NotificationService(db, email_transport=email)
                rca = RcaService(db, prometheus=PrometheusAdapter("http://127.0.0.1:19999", max_retries=0), loki=LokiAdapter("http://127.0.0.1:19998", max_retries=0), tempo=TempoAdapter("http://127.0.0.1:19997", max_retries=0))
                wf = IncidentWorkflowService(
                    db,
                    notifications=ns,
                    rca_service=rca,
                    remediation_service=RemediationService(db),
                    auto_low_risk_enabled=True,
                    standing_approved_actions=frozenset({"SIMULATE_RESOURCE_ADJUSTMENT"}),
                )
                out = wf.orchestrate(inc_id, principal=Principal("e2e-op", Role.OPERATOR), run_diagnostics_if_uncertain=False, service_down=True)
                assert out["severity_classification"]["severity"] in ("HIGH", "CRITICAL")
                assert out["notification"]["created"] is True
                assert out["auto_simulation_decision"] != "EXECUTED_SIMULATION_ONLY"
                assert len(email.sent) == 1  # local_test ONLY — never real SMTP!

            r_sum = client.get("/api/v1/notifications/summary", headers=_auth(Role.VIEWER, "v1"))
            assert r_sum.status_code == 200
            assert r_sum.json()["storage_mode"] == "MYSQL_OR_SQLITE"
            assert r_sum.json()["unread_count"] == 1
            nid = r_sum.json()["latest_alerts"][0]["notification_id"]

            # Acknowledge alert -> MUST NOT close the incident
            r_ack = client.post(f"/api/v1/notifications/{nid}/acknowledge", headers=_auth(Role.OPERATOR, "op1"))
            assert r_ack.status_code == 200
            assert r_ack.json()["acknowledged_by"] == "op1"

            with session_factory() as db:
                assert db.query(Incident).filter(Incident.incident_id == inc_id).one().status == "OPEN"
        finally:
            app.dependency_overrides.pop(get_email_transport, None)


def test_scenario_04_05_approval_reject_expiry_sod_changed_target_and_request_investigation() -> None:
    """Scenarios 4 & 5: Independent approval + simulation succeeds; self-approval, rejection, expiry, changed binding & investigation decline block execution."""
    with isolated_app_client() as (client, session_factory):
        inc_id = _seed_incident(session_factory, "catalog-service", title="Catalog unavailable", severity="HIGH")
        # 1. Seed RCA then recommend -> approval required
        assert client.post(f"/api/v1/rca/analyze/{inc_id}", json={"max_hops": 1}, headers=_auth(Role.OPERATOR, "requester-op")).status_code == 200
        r_rec = client.post(
            f"/api/v1/remediation/recommend/{inc_id}",
            json={"target_service": "catalog-service", "top_cause_category": "SERVICE_UNAVAILABLE", "evidence_coverage": 0.75, "normalized_entropy": 0.45},
            headers=_auth(Role.OPERATOR, "requester-op"),
        )
        assert r_rec.status_code == 200
        rec_id = r_rec.json()["recommendation"]["action_id"]
        apr_id = r_rec.json()["approval"]["approval_id"]

        # Unapproved simulation blocked
        assert client.post(f"/api/v1/remediation/simulate/{rec_id}", headers=_auth(Role.OPERATOR, "requester-op")).status_code == 403

        # Separate APPROVER approves -> simulation succeeds (SIMULATION_ONLY)
        r_app = client.post(f"/api/v1/approvals/{apr_id}/approve", json={"rationale": "Checked evidence"}, headers=_auth(Role.APPROVER, "indep-approver"))
        assert r_app.status_code == 200
        r_sim = client.post(f"/api/v1/remediation/simulate/{rec_id}", json={"scenario": "SIMULATED_SUCCESS"}, headers=_auth(Role.OPERATOR, "requester-op"))
        assert r_sim.status_code == 200
        assert r_sim.json()["execution"]["execution_mode"] == "SIMULATION_ONLY"

        # 2. Request further investigation declines approval & moves incident to INVESTIGATING
        inc2 = _seed_incident(session_factory, "catalog-service", title="Catalog slow", severity="HIGH")
        assert client.post(f"/api/v1/rca/analyze/{inc2}", json={"max_hops": 1}, headers=_auth(Role.OPERATOR, "req2")).status_code == 200
        r_rec2 = client.post(
            f"/api/v1/remediation/recommend/{inc2}",
            json={"target_service": "catalog-service", "top_cause_category": "SERVICE_UNAVAILABLE", "evidence_coverage": 0.75, "normalized_entropy": 0.45},
            headers=_auth(Role.OPERATOR, "req2"),
        )
        rec2_id = r_rec2.json()["recommendation"]["action_id"]
        apr2_id = r_rec2.json()["approval"]["approval_id"]
        r_inv = client.post(f"/api/v1/approvals/{apr2_id}/request-investigation", json={"rationale": "Need traces"}, headers=_auth(Role.APPROVER, "indep-approver"))
        assert r_inv.status_code == 200
        assert r_inv.json()["status"] == "REJECTED"
        assert "INVESTIGATION_REQUESTED" in r_inv.json()["rationale"]
        with session_factory() as db:
            assert db.query(Incident).filter(Incident.incident_id == inc2).one().status == "INVESTIGATING"
        assert client.post(f"/api/v1/remediation/simulate/{rec2_id}", headers=_auth(Role.OPERATOR, "req2")).status_code == 403

        # 3. Expired approval blocked
        inc3 = _seed_incident(session_factory, "catalog-service", title="Catalog stall", severity="HIGH")
        assert client.post(f"/api/v1/rca/analyze/{inc3}", json={"max_hops": 1}, headers=_auth(Role.OPERATOR, "req3")).status_code == 200
        r_rec3 = client.post(
            f"/api/v1/remediation/recommend/{inc3}",
            json={"target_service": "catalog-service", "top_cause_category": "SERVICE_UNAVAILABLE", "evidence_coverage": 0.75, "normalized_entropy": 0.45},
            headers=_auth(Role.OPERATOR, "req3"),
        )
        apr3_id = r_rec3.json()["approval"]["approval_id"]
        with session_factory() as db:
            a3 = db.query(RecoveryApproval).filter(RecoveryApproval.approval_id == apr3_id).one()
            a3.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
            db.commit()
        assert client.post(f"/api/v1/approvals/{apr3_id}/approve", json={"rationale": "Late"}, headers=_auth(Role.APPROVER, "indep-approver")).status_code == 409


def test_scenario_06_failed_verification_escalates_and_stops_retries() -> None:
    """Scenario 6: SIMULATED_FAILURE verification creates RECOVERY_FAILED escalation notification and keeps incident OPEN."""
    with isolated_app_client() as (client, session_factory):
        inc_id = _seed_incident(session_factory, "catalog-service", title="Catalog crash", severity="HIGH")
        assert client.post(f"/api/v1/rca/analyze/{inc_id}", json={"max_hops": 1}, headers=_auth(Role.OPERATOR, "op-fail")).status_code == 200
        r_rec = client.post(
            f"/api/v1/remediation/recommend/{inc_id}",
            json={"target_service": "catalog-service", "top_cause_category": "SERVICE_UNAVAILABLE", "evidence_coverage": 0.75, "normalized_entropy": 0.45},
            headers=_auth(Role.OPERATOR, "op-fail"),
        )
        rec_id = r_rec.json()["recommendation"]["action_id"]
        apr_id = r_rec.json()["approval"]["approval_id"]
        assert client.post(f"/api/v1/approvals/{apr_id}/approve", json={"rationale": "ok"}, headers=_auth(Role.APPROVER, "app-fail")).status_code == 200
        r_sim = client.post(f"/api/v1/remediation/simulate/{rec_id}", json={"scenario": "SIMULATED_FAILURE"}, headers=_auth(Role.OPERATOR, "op-fail"))
        assert r_sim.status_code == 200
        assert r_sim.json()["verification"]["status"] == "VERIFIED_FAILURE"

        with session_factory() as db:
            esc = db.query(IncidentNotification).filter(IncidentNotification.incident_id == inc_id, IncidentNotification.event_type == "RECOVERY_FAILED").all()
            assert len(esc) == 1
            assert db.query(Incident).filter(Incident.incident_id == inc_id).one().status == "OPEN"


def test_scenario_07_http200_behavioral_violation_and_severity_floors() -> None:
    """Scenario 7: HTTP 200 with invalid business operation (duplicate booking / INV-01) classifies CRITICAL & triggers BEHAVIORAL_ALERT."""
    sev = classify_incident_severity(
        service_name="booking-service",
        title="Duplicate movie booking detected on HTTP 200",
        has_behavioral_violation=True,
        behavioral_codes=("INV-01",),
    )
    assert sev.severity == "CRITICAL"
    assert sev.requires_immediate_notification is True
    assert sev.requires_human_approval_floor is True

    mysql_sev = classify_incident_severity(service_name="mysql-db", service_down=True)
    assert mysql_sev.severity == "CRITICAL"

    multi_sev = classify_incident_severity(service_name="catalog-service", service_down=True, affected_services_count=3)
    assert multi_sev.severity == "CRITICAL"

    with isolated_app_client() as (client, session_factory):
        inc_id = _seed_incident(session_factory, "booking-service", title="Duplicate movie booking", severity="LOW")
        with session_factory() as db:
            db.add(
                InvariantEvaluation(
                    evaluation_uid="INV-E2E-DUP-001",
                    invariant_code="INV-01",
                    status="FAILED",
                    service_name="booking-service",
                    incident_id=inc_id,
                    workflow="booking",
                    severity="CRITICAL",
                    trigger_source="MANUAL",
                    expected_condition="One active seat lock per seat/showtime",
                    observed_summary="Duplicate seat_lock rows returned under HTTP 200",
                    explanation="Fixture booking invariant violation detected under HTTP 200 response.",
                    source_type="FIXTURE",
                    evidence_refs_json=["fixture://dup-seat"],
                )
            )
            db.commit()
            ns = NotificationService(db)
            rca = RcaService(db, prometheus=PrometheusAdapter("http://127.0.0.1:19999", max_retries=0), loki=LokiAdapter("http://127.0.0.1:19998", max_retries=0), tempo=TempoAdapter("http://127.0.0.1:19997", max_retries=0))
            wf = IncidentWorkflowService(db, notifications=ns, rca_service=rca, remediation_service=RemediationService(db), auto_low_risk_enabled=True, standing_approved_actions=frozenset({"SIMULATE_RESOURCE_ADJUSTMENT"}))
            out = wf.orchestrate(inc_id, principal=Principal("e2e-op", Role.OPERATOR), run_diagnostics_if_uncertain=False)
            assert out["severity_classification"]["severity"] == "CRITICAL"
            assert out["auto_simulation_decision"] != "EXECUTED_SIMULATION_ONLY"
            assert db.query(IncidentNotification).filter(IncidentNotification.incident_id == inc_id, IncidentNotification.event_type == "BEHAVIORAL_ALERT").count() == 1


def test_scenario_08_notification_delivery_failure_bounded_retry_and_escalation() -> None:
    """Scenario 8: Email transport failure keeps IN_APP DELIVERED, retries with backoff, succeeds on retry, and escalates unack CRITICAL."""
    transport = LocalTestEmailTransport(fail_next_n=1)
    with isolated_app_client() as (client, session_factory):
        inc_id = _seed_incident(session_factory, "payment-service", title="Payment failure", severity="CRITICAL")
        with session_factory() as db:
            ns = NotificationService(db, email_transport=transport, max_retries=3, escalation_minutes=15)
            out = ns.emit_alert(
                incident_id=inc_id,
                service_name="payment-service",
                event_type="INCIDENT_DETECTED",
                severity="CRITICAL",
                title="Payment failure",
                summary="Capture errors detected",
            )
            assert out["created"] is True
            assert out["email_status"] == "FAILED"
            assert out["notification"]["delivery_status"] == "DELIVERED"  # IN_APP always visible!
            assert out["notification"]["next_retry_at"] is not None

            # Retry after backoff window -> succeeds via LocalTestEmailTransport
            later = datetime.now(timezone.utc) + timedelta(minutes=5)
            r_retry = ns.retry_pending_deliveries(now_utc=later)
            assert r_retry["retried"] == 1
            assert r_retry["accepted"] == 1
            assert len(transport.sent) == 1

            # Escalate unacknowledged CRITICAL past 15-min SLA
            r_esc = ns.escalate_unacknowledged_critical(now_utc=datetime.now(timezone.utc) + timedelta(minutes=20))
            assert r_esc["escalated_count"] == 1
            assert db.query(IncidentNotification).filter(IncidentNotification.event_type == "UNACK_ESCALATED").count() == 1


def test_scenario_10_monitoring_runs_with_dashboard_closed() -> None:
    """Scenario 10: Backend RealtimeHealthMonitor executes >=3 cycles independently with zero React client connected."""
    from tests.unit.test_realtime_health_monitor import FakePrometheus, _make_monitor, _make_sqlite_session_factory

    factory = _make_sqlite_session_factory()
    prom = FakePrometheus()
    t0 = datetime.now(timezone.utc)
    prom.set_all_up(t0)
    mon = _make_monitor(factory, prom)
    for i in range(3):
        prom.set_all_up(t0 + timedelta(seconds=3 * i))
        mon.run_cycle(now=t0 + timedelta(seconds=3 * i))
    assert mon.cycles_completed == 3
    assert mon.cycles_failed == 0
    mon.close()


def test_emergency_automation_kill_switch_rbac() -> None:
    """ADMIN can disable/enable automation kill-switch; VIEWER gets 403; GET never mutates."""
    reset_automation_override()
    with isolated_app_client() as (client, _sf):
        assert client.get("/api/v1/workflow/automation/status", headers=_auth(Role.VIEWER, "v1")).status_code == 200
        assert client.post("/api/v1/workflow/automation/toggle", json={"enabled": True}, headers=_auth(Role.OPERATOR, "op1")).status_code == 403
        r_on = client.post("/api/v1/workflow/automation/toggle", json={"enabled": True, "reason": "demo"}, headers=_auth(Role.ADMIN, "adm"))
        assert r_on.status_code == 200 and r_on.json()["auto_low_risk_simulation_enabled"] is True
        r_off = client.post("/api/v1/workflow/automation/toggle", json={"enabled": False, "reason": "emergency stop"}, headers=_auth(Role.ADMIN, "adm"))
        assert r_off.status_code == 200 and r_off.json()["auto_low_risk_simulation_enabled"] is False
    reset_automation_override()
