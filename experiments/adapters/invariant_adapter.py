from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.app.invariants import BusinessObservation, EvaluationStatus, InvariantEvaluationEngine, InvariantRegistry
from experiments.fixtures.telemetry_fixtures import ScenarioTelemetryFixture


@dataclass(frozen=True)
class InvariantAdapterOutput:
    evaluation_dicts: list[dict[str, Any]] = field(default_factory=list)
    overall_status: str = "INSUFFICIENT_EVIDENCE"
    evidence_refs: list[str] = field(default_factory=list)
    anomaly_kinds: list[str] = field(default_factory=list)


def evaluate_live_inv06(
    *,
    gateway_base_url: str = "http://localhost:8080",
    timeout_sec: float = 5.0,
) -> InvariantAdapterOutput:
    """Execute the single approved read-only live API invariant (INV-06). Zero DB access."""
    url = f"{gateway_base_url.rstrip('/')}/api/bookings/internal/active-count"
    gw_status: int | None = None
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            gw_status = int(resp.status)
    except urllib.error.HTTPError as exc:
        gw_status = int(exc.code)
    except Exception:
        gw_status = None

    reg = InvariantRegistry()
    eng = InvariantEvaluationEngine(registry=reg)
    inv06 = reg.get("INV-06")
    assert inv06 is not None
    now = datetime.now(timezone.utc)
    obs = BusinessObservation(
        invariant_code="INV-06",
        service_name="api-gateway",
        workflow="gateway_security",
        workflow_ref="f01-live-check",
        observed_at=now,
        data={"gateway_internal_http_status": gw_status} if gw_status is not None else {},
        source_type="LIVE_API",
        external_ref=url,
        http_status=gw_status,
        infrastructure_status="NORMAL",
    )
    res = eng.evaluate(inv06, obs)
    row = {
        "evaluation_uid": res.evaluation_uid,
        "invariant_code": res.invariant_code,
        "service_name": res.service_name,
        "workflow": res.workflow,
        "workflow_ref": res.workflow_ref,
        "status": res.status.value,
        "severity": res.severity,
        "explanation": res.explanation,
        "observed_summary": res.observed_summary,
        "data_quality": res.data_quality,
        "source_type": "LIVE_API",
        "external_ref": url,
        "incident_id": None,
        "evaluated_at": now,
    }
    return InvariantAdapterOutput(
        evaluation_dicts=[row],
        overall_status=res.status.value,
        evidence_refs=[url],
        anomaly_kinds=[res.anomaly_kind.value] if res.anomaly_kind else [],
    )


def evaluate_invariants_for_scenario(
    fixture: ScenarioTelemetryFixture,
    *,
    incident_id: int,
) -> InvariantAdapterOutput:
    """Evaluate fixture-backed Phase 8 invariants honestly without executing pending RO SQL."""
    if not fixture.invariant_observations:
        return InvariantAdapterOutput(overall_status="INSUFFICIENT_EVIDENCE")

    reg = InvariantRegistry()
    eng = InvariantEvaluationEngine(registry=reg)
    rows: list[dict[str, Any]] = []
    refs: list[str] = []
    kinds: list[str] = []
    statuses: list[str] = []

    for item in fixture.invariant_observations:
        inv_code = str(item["invariant_code"])
        inv_def = reg.get(inv_code)
        if inv_def is None:
            continue
        obs = BusinessObservation(
            invariant_code=inv_code,
            service_name=str(item["service_name"]),
            workflow=str(item.get("workflow", inv_def.workflow)),
            workflow_ref=str(item.get("workflow_ref", fixture.scenario_id)),
            observed_at=fixture.base_time_utc,
            data=dict(item.get("payload", {})),
            source_type=str(item.get("source_type", "FIXTURE")),
            external_ref=str(item.get("external_ref", f"fixture://{fixture.scenario_id}/{inv_code}")),
            http_status=item.get("http_status"),
            infrastructure_status=str(item.get("infrastructure_status", "NORMAL")),
        )
        eval_clock = fixture.base_time_utc + timedelta(seconds=max(inv_def.grace_period_sec + 1, 30))
        res = eng.evaluate(inv_def, obs, now_utc=eval_clock)
        statuses.append(res.status.value)
        if res.anomaly_kind:
            kinds.append(res.anomaly_kind.value)
        refs.append(obs.external_ref)
        rows.append(
            {
                "evaluation_uid": res.evaluation_uid,
                "invariant_code": res.invariant_code,
                "service_name": res.service_name,
                "workflow": res.workflow,
                "workflow_ref": res.workflow_ref,
                "status": res.status.value,
                "severity": res.severity,
                "explanation": res.explanation,
                "observed_summary": res.observed_summary,
                "data_quality": res.data_quality,
                "source_type": obs.source_type,
                "external_ref": obs.external_ref,
                "incident_id": incident_id,
                "evaluated_at": fixture.base_time_utc,
            }
        )

    if EvaluationStatus.FAILED.value in statuses:
        overall = EvaluationStatus.FAILED.value
    elif EvaluationStatus.PASSED.value in statuses and len(statuses) == statuses.count(EvaluationStatus.PASSED.value):
        overall = EvaluationStatus.PASSED.value
    elif EvaluationStatus.NOT_EVALUATED.value in statuses:
        overall = EvaluationStatus.NOT_EVALUATED.value
    else:
        overall = EvaluationStatus.INSUFFICIENT_EVIDENCE.value

    return InvariantAdapterOutput(
        evaluation_dicts=rows,
        overall_status=overall,
        evidence_refs=sorted(set(refs)),
        anomaly_kinds=kinds,
    )
