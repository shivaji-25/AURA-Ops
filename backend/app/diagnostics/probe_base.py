from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ProbeOutcome(StrEnum):
    NORMAL = "NORMAL"
    ELEVATED = "ELEVATED"
    CRITICAL = "CRITICAL"
    INCONCLUSIVE = "INCONCLUSIVE"


class ProbeExecStatus(StrEnum):
    SUCCESS = "SUCCESS"
    TIMEOUT = "TIMEOUT"
    FAILED = "FAILED"
    INCONCLUSIVE = "INCONCLUSIVE"
    UNAVAILABLE = "UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"


@dataclass(frozen=True)
class ProbeDefinition:
    """Declarative metadata for a strictly read-only, allowlisted diagnostic probe."""

    probe_code: str
    name: str
    probe_kind: str  # "ADDITIONAL_TELEMETRY" (Prom/Loki/Tempo) | "ACTIVE_CHECK" (read-only health/probe)
    adapter_type: str  # "PROMETHEUS" | "LOKI" | "TEMPO" | "HTTP_HEALTH"
    applicable_categories: tuple[str, ...]
    purpose: str
    outcomes: tuple[str, ...] = ("NORMAL", "ELEVATED", "CRITICAL", "INCONCLUSIVE")
    estimated_cost: float = 1.0
    timeout_sec: float = 5.0
    cooldown_sec: int = 60
    max_calls_per_minute: int = 10
    required_permission: str = "OPERATOR"
    is_read_only: bool = True
    freshness_sec: int = 60
    safety_class: str = "SAFE_READ_ONLY"
    is_enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)
