from __future__ import annotations

from dataclasses import dataclass

from .probe_base import ProbeDefinition

ROLE_RANK = {
    "VIEWER": 1,
    "OPERATOR": 2,
    "SYSTEM_AGENT": 2,
    "APPROVER": 3,
    "ADMIN": 4,
}


@dataclass(frozen=True)
class EligibilityResult:
    eligible: bool
    exclusion_reason: str | None = None


def check_probe_eligibility(
    probe: ProbeDefinition,
    *,
    target_service: str,
    actor_role: str,
    budget_remaining: float,
    already_executed_codes: set[str],
    in_cooldown_codes: set[str],
    available_sources: set[str],
    remaining_time_sec: float,
    calls_in_last_minute: int = 0,
) -> EligibilityResult:
    if not probe.is_enabled:
        return EligibilityResult(False, "PROBE_DISABLED")
    if not probe.is_read_only:
        return EligibilityResult(False, "UNSAFE_NOT_READ_ONLY")
    if probe.estimated_cost <= 0.0:
        return EligibilityResult(False, "INVALID_NON_POSITIVE_COST")
    if ROLE_RANK.get(actor_role, 0) < ROLE_RANK.get(probe.required_permission, 99):
        return EligibilityResult(False, "INSUFFICIENT_PERMISSION")
    if probe.metadata.get("invariant_code") is not None and "BEHAVIORAL_API" not in available_sources:
        return EligibilityResult(False, "SOURCE_UNAVAILABLE:BEHAVIORAL_API")
    if probe.adapter_type in ("PROMETHEUS", "LOKI", "TEMPO") and probe.adapter_type not in available_sources:
        return EligibilityResult(False, f"SOURCE_UNAVAILABLE:{probe.adapter_type}")
    if target_service in ("frontend", "mysql-db") and probe.adapter_type in ("PROMETHEUS", "TEMPO", "HTTP_HEALTH"):
        return EligibilityResult(False, "NO_EXPORTER_FOR_SERVICE")
    if probe.probe_code in already_executed_codes:
        return EligibilityResult(False, "DUPLICATE_FRESH_EVIDENCE")
    if probe.probe_code in in_cooldown_codes:
        return EligibilityResult(False, "IN_COOLDOWN")
    if calls_in_last_minute >= probe.max_calls_per_minute:
        return EligibilityResult(False, "RATE_LIMITED")
    if probe.estimated_cost > budget_remaining:
        return EligibilityResult(False, "BUDGET_EXCEEDED")
    if probe.timeout_sec > remaining_time_sec:
        return EligibilityResult(False, "TIME_BUDGET_EXCEEDED")
    return EligibilityResult(True, None)
