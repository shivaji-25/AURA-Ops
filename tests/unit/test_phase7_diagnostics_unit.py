"""Unit tests for AURA-Ops Phase 7 Uncertainty-Guided Active Observability (synthetic fixtures)."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import Role, create_access_token
from backend.app.database import Base, get_db
from backend.app.diagnostics import (
    BeliefProvenance,
    DiagnosticCostEstimator,
    OutcomeLikelihoodModel,
    ProbeDefinition,
    ProbeRegistry,
    ProbeSelector,
    StoppingConfig,
    bayesian_belief_update,
    compute_brier_score,
    compute_expected_information_gain,
    estimate_beliefs_from_scores,
    evaluate_stopping_policy,
    shannon_entropy_bits,
    summarize_diagnostic_strategy,
    summarize_uncertainty,
    validate_probability_distribution,
)
from backend.app.main import create_app

TEST_SECRET = "phase7-unit-test-secret-minimum-32-chars-long"


def test_shannon_entropy_exact_identities() -> None:
    assert abs(shannon_entropy_bits({"a": 1.0, "b": 0.0}) - 0.0) < 1e-9
    assert abs(shannon_entropy_bits({"a": 0.5, "b": 0.5}) - 1.0) < 1e-9
    assert abs(shannon_entropy_bits({f"c{i}": 0.25 for i in range(4)}) - 2.0) < 1e-9
    assert abs(shannon_entropy_bits({f"c{i}": 0.20 for i in range(5)}) - math.log2(5)) < 1e-9

    u1 = summarize_uncertainty({"only": 1.0})
    assert u1.entropy_bits == 0.0
    assert u1.normalized_entropy == 0.0

    with pytest.raises(ValueError):
        validate_probability_distribution({"a": 0.6, "b": 0.6})
    with pytest.raises(ValueError):
        validate_probability_distribution({"a": -0.1, "b": 1.1})


def test_belief_estimator_provenance_and_edge_cases() -> None:
    tied = estimate_beliefs_from_scores({"A": 0.5, "B": 0.5, "C": 0.5, "D": 0.5, "E": 0.5})
    assert tied.provenance == BeliefProvenance.PRIOR_BASED
    assert abs(sum(tied.beliefs.values()) - 1.0) < 1e-9
    assert all(abs(p - 0.2) < 1e-9 for p in tied.beliefs.values())

    varied = estimate_beliefs_from_scores({"A": -10.0, "B": 2.0}, temperature=1.0)
    assert varied.provenance == BeliefProvenance.HEURISTIC
    assert varied.beliefs["B"] > varied.beliefs["A"]
    assert abs(sum(varied.beliefs.values()) - 1.0) < 1e-9


def test_eig_perfect_uninformative_partial_and_missing_model() -> None:
    prior = {"CAT_A:svc": 0.5, "CAT_B:svc": 0.5}

    # Perfectly informative probe -> IG == 1.0 bit
    m_perf = OutcomeLikelihoodModel(
        tables={
            "p_perf": {
                "CAT_A": {"O1": 1.0, "O2": 0.0},
                "CAT_B": {"O1": 0.0, "O2": 1.0},
            }
        }
    )
    r_perf = compute_expected_information_gain(prior, "p_perf", m_perf)
    assert r_perf.status == "OK"
    assert abs(r_perf.expected_information_gain_bits - 1.0) < 1e-6

    # Completely uninformative probe -> IG == 0.0 bits
    m_null = OutcomeLikelihoodModel(
        tables={
            "p_null": {
                "CAT_A": {"O1": 0.5, "O2": 0.5},
                "CAT_B": {"O1": 0.5, "O2": 0.5},
            }
        }
    )
    r_null = compute_expected_information_gain(prior, "p_null", m_null)
    assert r_null.status == "OK"
    assert abs(r_null.expected_information_gain_bits - 0.0) < 1e-6

    # Missing likelihood model -> LIKELIHOOD_UNAVAILABLE
    r_miss = compute_expected_information_gain(prior, "unknown_probe", m_null)
    assert r_miss.status == "LIKELIHOOD_UNAVAILABLE"
    assert r_miss.expected_information_gain_bits is None


def test_bayesian_update_and_entropy_increase_on_unexpected_obs() -> None:
    prior = {"CPU_SATURATION:svc": 0.85, "DB_POOL_EXHAUSTION:svc": 0.15}
    lk = OutcomeLikelihoodModel(
        tables={
            "probe_jvm_resources": {
                "CPU_SATURATION": {"NORMAL": 0.10, "CRITICAL": 0.90},
                "DB_POOL_EXHAUSTION": {"NORMAL": 0.90, "CRITICAL": 0.10},
            }
        }
    )
    # Unexpected NORMAL reading contradicts high-confidence CPU belief -> entropy INCREASES (delta < 0)!
    upd = bayesian_belief_update(prior, "probe_jvm_resources", "NORMAL", lk)
    assert upd.updated is True
    assert upd.entropy_delta_bits < 0.0
    assert upd.posterior_beliefs["DB_POOL_EXHAUSTION:svc"] > prior["DB_POOL_EXHAUSTION:svc"]


def test_cost_model_registry_safety_and_utility_selection() -> None:
    with pytest.raises(ValueError):
        ProbeRegistry([ProbeDefinition("bad", "Bad", "ACTIVE_CHECK", "HTTP_HEALTH", (), "nope", is_read_only=False)])
    with pytest.raises(ValueError):
        ProbeRegistry([ProbeDefinition("bad_cost", "BadCost", "ACTIVE_CHECK", "HTTP_HEALTH", (), "nope", estimated_cost=0.0)])

    cost_est = DiagnosticCostEstimator()
    assert cost_est.measure_actual_cost(latency_ms=100, request_count=1, volume_bytes=512) > 0.0

    sel = ProbeSelector()
    prior = {
        "DOWNSTREAM_LATENCY:catalog-service": 0.2,
        "NETWORK_DELAY:catalog-service": 0.2,
        "APP_EXCEPTION:catalog-service": 0.2,
        "DEPENDENCY_FAILURE:catalog-service": 0.2,
        "SERVICE_UNAVAILABLE:catalog-service": 0.2,
    }
    dec = sel.select_next(prior_beliefs=prior, target_service="catalog-service", strategy="IG_OVER_COST")
    assert dec.status == "SELECTED"
    assert dec.selected_probe_code is not None

    # No exporter on frontend excludes Prometheus/Tempo/Health probes safely
    dec_fe = sel.select_next(prior_beliefs=prior, target_service="frontend", strategy="IG_OVER_COST", available_sources={"PROMETHEUS", "TEMPO", "HTTP_HEALTH"})
    assert dec_fe.status == "NO_ELIGIBLE_PROBE"

    # Budget exhaustion stops cleanly
    dec_b = sel.select_next(prior_beliefs=prior, target_service="catalog-service", budget_remaining=0.1)
    assert dec_b.status == "NO_ELIGIBLE_PROBE"


def test_stopping_policy_and_evaluation_utilities() -> None:
    cfg = StoppingConfig(max_probes=2, max_cost_budget=5.0)
    assert evaluate_stopping_policy(cfg, normalized_entropy=0.0, top_belief=1.0, probes_executed=0, cost_spent=0.0, elapsed_sec=0.0, candidate_count=1).reason == "SINGLE_CANDIDATE_REMAINING_UNVERIFIED"
    assert evaluate_stopping_policy(cfg, normalized_entropy=0.8, top_belief=0.3, probes_executed=2, cost_spent=1.0, elapsed_sec=1.0, candidate_count=4).reason == "MAX_PROBES_REACHED"
    assert evaluate_stopping_policy(cfg, normalized_entropy=0.8, top_belief=0.3, probes_executed=1, cost_spent=5.5, elapsed_sec=1.0, candidate_count=4).reason == "COST_BUDGET_EXHAUSTED"

    brier = compute_brier_score({"A": 1.0, "B": 0.0}, "A")
    assert abs(brier - 0.0) < 1e-9
    summary = summarize_diagnostic_strategy(strategy="IG_OVER_COST", sessions=[{"probe_count": 2, "cost_spent": 2.1, "entropy_reduction": 0.9, "beliefs": {"A": 0.8, "B": 0.2}, "ground_truth": "A"}])
    assert summary.brier_score is not None and summary.brier_score < 0.1


def test_diagnostics_api_rbac() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    app = create_app()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: Settings(database_url="sqlite://", aura_jwt_secret=TEST_SECRET, auth_required=True)
    client = TestClient(app)

    tok_v = {"Authorization": f"Bearer {create_access_token('v', Role.VIEWER, secret=TEST_SECRET)}"}
    tok_op = {"Authorization": f"Bearer {create_access_token('op', Role.OPERATOR, secret=TEST_SECRET)}"}
    assert client.get("/api/v1/diagnostics/probes").status_code == 401
    assert client.get("/api/v1/diagnostics/probes", headers=tok_v).status_code == 403
    assert client.get("/api/v1/diagnostics/probes", headers=tok_op).status_code == 200
    assert client.post("/api/v1/diagnostics/incidents/1/run", json={}, headers=tok_v).status_code == 403


def test_diagnostics_registry_all_read_only_and_dry_run_safety() -> None:
    from backend.app.diagnostics.probe_registry import ProbeRegistry

    reg = ProbeRegistry()
    probes = reg.list_all()
    assert len(probes) == 6
    for p in probes:
        assert p.is_read_only is True
        assert p.estimated_cost > 0.0
        assert p.timeout_sec > 0.0
        assert p.cooldown_sec >= 0

    # Confirm stopping policy never claims certainty when max probes or budget reached
    from backend.app.diagnostics.stopping_policy import StoppingConfig, evaluate_stopping_policy

    cfg = StoppingConfig(max_probes=2, max_cost_budget=1.0)
    d_max = evaluate_stopping_policy(
        cfg,
        normalized_entropy=0.89,
        top_belief=0.10,
        probes_executed=2,
        cost_spent=0.17,
        elapsed_sec=0.1,
        candidate_count=22,
    )
    assert d_max.should_stop is True
    assert d_max.reason == "MAX_PROBES_REACHED"

    d_single = evaluate_stopping_policy(
        cfg,
        normalized_entropy=0.0,
        top_belief=1.0,
        probes_executed=0,
        cost_spent=0.0,
        elapsed_sec=0.0,
        candidate_count=1,
    )
    assert d_single.should_stop is True
    assert d_single.reason == "SINGLE_CANDIDATE_REMAINING_UNVERIFIED"

