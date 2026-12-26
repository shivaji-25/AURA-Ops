from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class InvariantCategory(StrEnum):
    STATE_CONSISTENCY = "STATE_CONSISTENCY"
    TRANSACTION_CONSISTENCY = "TRANSACTION_CONSISTENCY"
    REFERENTIAL_INTEGRITY = "REFERENTIAL_INTEGRITY"
    AUTHORIZATION_CONSISTENCY = "AUTHORIZATION_CONSISTENCY"
    BUSINESS_RESPONSE_VALIDITY = "BUSINESS_RESPONSE_VALIDITY"
    TEMPORAL_CONSISTENCY = "TEMPORAL_CONSISTENCY"
    CROSS_SERVICE_CONSISTENCY = "CROSS_SERVICE_CONSISTENCY"


class EvaluationStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    NOT_EVALUATED = "NOT_EVALUATED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class AnomalyKind(StrEnum):
    OPERATIONAL_ANOMALY = "OPERATIONAL_ANOMALY"
    BEHAVIORAL_ANOMALY = "BEHAVIORAL_ANOMALY"
    COMBINED_ANOMALY = "COMBINED_ANOMALY"


class EvidenceAvailability(StrEnum):
    LIVE_API_EXECUTABLE = "LIVE_API_EXECUTABLE"
    PARTIAL_LIVE_API = "PARTIAL_LIVE_API"
    REQUIRES_RO_DB_APPROVAL = "REQUIRES_RO_DB_APPROVAL"


# Restricted, declarative operator allowlist (NEVER eval()/exec()/arbitrary SQL).
ALLOWED_OPERATORS: frozenset[str] = frozenset(
    {
        "eq",
        "ne",
        "lt",
        "lte",
        "gt",
        "gte",
        "exists",
        "not_null",
        "in_set",
        "all_equal",
        "unique_pairs",
        "no_time_overlap",
        "http_status_eq",
        "matches_prefix_suffix",
    }
)


@dataclass(frozen=True)
class InvariantCondition:
    """Validated declarative condition specification using allowlisted operators only."""

    operator: str
    field_path: str
    expected_value: Any = None
    compare_field: str | None = None
    description: str = ""

    def validate(self) -> None:
        if self.operator not in ALLOWED_OPERATORS:
            raise ValueError(
                f"Disallowed operator '{self.operator}'. Allowed: {sorted(ALLOWED_OPERATORS)}"
            )
        if not self.field_path or any(ch in self.field_path for ch in (";", "(", ")", " ", "\n")):
            raise ValueError(f"Invalid field_path '{self.field_path}'.")


@dataclass(frozen=True)
class BehavioralInvariantDef:
    """Versioned, validated definition of a real MyCineBook behavioral invariant."""

    invariant_code: str
    phase0_alias: str
    name: str
    description: str
    category: InvariantCategory
    related_services: tuple[str, ...]
    primary_service: str
    workflow: str
    precondition_field: str | None
    conditions: tuple[InvariantCondition, ...]
    required_evidence_sources: tuple[str, ...]
    availability: EvidenceAvailability
    severity: str
    source_file_ref: str
    evaluation_window_sec: int = 300
    grace_period_sec: int = 60
    max_staleness_sec: int = 600
    is_baseline_known_defect: bool = False
    baseline_note: str | None = None
    is_enabled: bool = True
    version: int = 1
    ambiguous_note: str | None = None

    def validate(self) -> None:
        if not self.invariant_code.startswith("INV-"):
            raise ValueError(f"Invalid invariant_code '{self.invariant_code}'.")
        if not self.conditions:
            raise ValueError(f"Invariant '{self.invariant_code}' must define at least one condition.")
        if self.grace_period_sec < 0 or self.evaluation_window_sec <= 0 or self.max_staleness_sec <= 0:
            raise ValueError(f"Invalid timing parameters for '{self.invariant_code}'.")
        if self.severity not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            raise ValueError(f"Invalid severity '{self.severity}' for '{self.invariant_code}'.")
        for cond in self.conditions:
            cond.validate()


@dataclass(frozen=True)
class BusinessObservation:
    """Sanitized, read-only business observation bundle fed to the invariant evaluator."""

    invariant_code: str
    service_name: str
    workflow: str
    workflow_ref: str | None
    observed_at: datetime
    data: dict[str, Any] = field(default_factory=dict)
    source_type: str = "FIXTURE"  # "LIVE_API" | "LOG" | "TRACE" | "RO_DB_VIEW" | "FIXTURE"
    external_ref: str | None = None
    http_status: int | None = None
    infrastructure_status: str = "UNKNOWN"  # "NORMAL" | "DEGRADED" | "UNKNOWN"
    is_pending: bool = False
    event_age_sec: float = 0.0
    duplicate_key: str | None = None


@dataclass(frozen=True)
class InvariantEvaluationResult:
    """Structured outcome of evaluating one behavioral invariant against an observation."""

    evaluation_uid: str
    invariant_code: str
    invariant_version: int
    service_name: str
    workflow: str
    workflow_ref: str | None
    status: EvaluationStatus
    severity: str
    anomaly_kind: AnomalyKind | None
    expected_condition: str
    observed_summary: str
    explanation: str
    data_quality: str  # "VALID" | "MISSING" | "STALE" | "PENDING" | "INCONCLUSIVE"
    evidence_refs: tuple[str, ...]
    http_status: int | None
    infrastructure_status: str
    violation_count: int
    is_baseline_known_defect: bool
    source_type: str
    evaluated_at: datetime
    duration_ms: float = 0.0
    should_create_incident: bool = False
