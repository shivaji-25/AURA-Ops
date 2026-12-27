from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import httpx

from backend.app.adapters import PrometheusAdapter, TempoAdapter
from backend.app.adapters.prometheus import GROUPED_METRIC_TEMPLATES, METRIC_TEMPLATES
from backend.app.invariants import (
    BusinessEvidenceCollector,
    BusinessObservation,
    EvaluationStatus,
    InvariantEvaluationEngine,
    VERIFIED_CINEBOOK_INVARIANTS,
)
from backend.app.normalization import normalize_metric_sample


def test_prometheus_http_templates_exclude_actuator_scrapes() -> None:
    http_keys = ("http_requests_total", "http_request_rate", "http_error_rate", "http_latency_p95")
    for key in http_keys:
        assert 'uri!~"/actuator.*"' in METRIC_TEMPLATES[key].promql_template, key
    for key in ("http_request_rate", "http_error_rate", "http_latency_p95"):
        assert 'uri!~"/actuator.*"' in GROUPED_METRIC_TEMPLATES[key], key


def test_tempo_search_traces_excludes_actuator_by_default() -> None:
    seen_queries: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_queries.append(request.url.params.get("q"))
        return httpx.Response(200, json={"traces": []})

    adapter = TempoAdapter("http://mock-tempo:3200", max_retries=0, transport=httpx.MockTransport(handler))
    adapter.search_traces(limit=5)
    adapter.search_traces(service="catalog-service", limit=5)
    adapter.search_traces(service="catalog-service", limit=5, exclude_actuator=False)

    assert seen_queries[0] == '{ name !~ ".*actuator.*" }'
    assert seen_queries[1] == '{ resource.service.name="catalog-service" && name !~ ".*actuator.*" }'
    assert seen_queries[2] == '{ resource.service.name="catalog-service" }'


def test_evidence_collector_infra_status_uses_query_instant() -> None:
    class _PromUp:
        def query_instant(self, service: str, metric_key: str):
            assert metric_key == "service_up"
            val = "1" if service == "api-gateway" else "0"
            return normalize_metric_sample(
                service_name=service,
                metric_name=metric_key,
                unit="state",
                raw_value=val,
                observed_at=datetime.now(timezone.utc),
                external_ref=f"prom://{service}",
                source_available=True,
            )

    collector = BusinessEvidenceCollector(prometheus=_PromUp())
    assert collector._infra_status("api-gateway") == "NORMAL"
    assert collector._infra_status("booking-service") == "DEGRADED"


def test_invariant_engine_distinguishes_empty_ro_view_from_unapproved() -> None:
    engine = InvariantEvaluationEngine()
    inv = next(i for i in VERIFIED_CINEBOOK_INVARIANTS if i.invariant_code == "INV-01")
    now = datetime.now(timezone.utc)

    empty_obs = BusinessObservation(
        invariant_code="INV-01",
        service_name="booking-service",
        workflow=inv.workflow,
        workflow_ref="inv-01",
        observed_at=now,
        data={},
        source_type="RO_DB_VIEW",
        external_ref="ro_db://v_inv01_booking_seat_lock#empty",
        http_status=None,
        infrastructure_status="NORMAL",
    )
    res_empty = engine.evaluate(inv, empty_obs)
    assert res_empty.status == EvaluationStatus.INSUFFICIENT_EVIDENCE
    assert "no eligible CineBook workflow rows" in res_empty.explanation
    assert "not approved" not in res_empty.explanation

    blocked_obs = BusinessObservation(
        invariant_code="INV-01",
        service_name="booking-service",
        workflow=inv.workflow,
        workflow_ref=None,
        observed_at=now,
        data={},
        source_type="RO_DB_VIEW",
        external_ref="blocked://ro-db-approval-required/INV-01",
        http_status=None,
        infrastructure_status="UNKNOWN",
    )
    res_blocked = engine.evaluate(inv, blocked_obs)
    assert res_blocked.status == EvaluationStatus.INSUFFICIENT_EVIDENCE
    assert "RO DB view approval required" in res_blocked.explanation
