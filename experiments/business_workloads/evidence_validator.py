from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from backend.app.invariants import (
    BusinessEvidenceCollector,
    EvaluationStatus,
    InvariantEvaluationEngine,
    InvariantRegistry,
    ReadOnlyEvidenceDbAdapter,
)

from .config import WorkloadConfig


@dataclass(frozen=True)
class ValidationReport:
    results: list[dict[str, Any]]
    total_registered: int
    conclusive_count: int
    passed_count: int
    failed_count: int
    insufficient_count: int
    conclusive_coverage_pct: float
    pass_rate_pct: float | None
    total_duration_ms: float


def validate_isolated_invariants(cfg: WorkloadConfig) -> ValidationReport:
    """Evaluate INV-01..INV-11 against isolated aura_test_ro_views + live gateway (INV-06)."""
    ro_env = cfg.load_ro_env()
    adapter = ReadOnlyEvidenceDbAdapter(
        enabled=bool(ro_env.get("AURA_TEST_RO_PASSWORD")),
        host=ro_env.get("AURA_TEST_RO_HOST", "127.0.0.1"),
        port=int(ro_env.get("AURA_TEST_RO_PORT", "3307")),
        username=ro_env.get("AURA_TEST_RO_USER", "aura_test_ro"),
        password=ro_env.get("AURA_TEST_RO_PASSWORD", ""),
        database=ro_env.get("AURA_TEST_RO_DB", cfg.ro_view_schema),
        query_timeout_seconds=cfg.timeout_sec,
    )
    collector = BusinessEvidenceCollector(
        gateway_base_url=cfg.gateway_url,
        db_evidence=adapter,
        timeout_sec=cfg.timeout_sec,
    )
    registry = InvariantRegistry()
    engine = InvariantEvaluationEngine(registry=registry)

    t0 = time.perf_counter()
    results: list[dict[str, Any]] = []
    for inv in registry.list_all():
        obs = collector.collect(inv)
        res = engine.evaluate(inv, obs)
        results.append(
            {
                "invariant_code": inv.invariant_code,
                "service": inv.primary_service,
                "source_type": res.source_type,
                "status": res.status.value,
                "duration_ms": res.duration_ms,
                "observed_summary": res.observed_summary,
                "expected_condition": res.expected_condition,
                "explanation": res.explanation,
            }
        )
    total_ms = round((time.perf_counter() - t0) * 1000, 2)

    passed = sum(1 for r in results if r["status"] == EvaluationStatus.PASSED.value)
    failed = sum(1 for r in results if r["status"] == EvaluationStatus.FAILED.value)
    insuff = sum(1 for r in results if r["status"] == EvaluationStatus.INSUFFICIENT_EVIDENCE.value)
    conclusive = passed + failed
    total = len(results)
    cov = round((conclusive / total) * 100.0, 2) if total else 0.0
    pass_rate = round((passed / conclusive) * 100.0, 2) if conclusive else None

    return ValidationReport(
        results=results,
        total_registered=total,
        conclusive_count=conclusive,
        passed_count=passed,
        failed_count=failed,
        insufficient_count=insuff,
        conclusive_coverage_pct=cov,
        pass_rate_pct=pass_rate,
        total_duration_ms=total_ms,
    )
