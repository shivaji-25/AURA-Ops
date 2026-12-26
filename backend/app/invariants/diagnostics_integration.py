from __future__ import annotations

from dataclasses import dataclass

from ..diagnostics.probe_base import ProbeDefinition

# Strictly read-only, allowlisted behavioral evidence probes integrated with Phase 7.
# NOTE: No fabricated empirical likelihood tables! Callers receive LIKELIHOOD_UNAVAILABLE
# from Phase 7's OutcomeLikelihoodModel until Phase 11/12 collects labeled multi-fault data.
BEHAVIORAL_DIAGNOSTIC_PROBES: tuple[ProbeDefinition, ...] = (
    ProbeDefinition(
        probe_code="probe_gateway_internal_block",
        name="Gateway Internal Route Block Check (INV-06)",
        probe_kind="ACTIVE_CHECK",
        adapter_type="HTTP_HEALTH",
        applicable_categories=("AUTHORIZATION_POLICY_BYPASS", "DEPENDENCY_FAILURE"),
        purpose="Verify public API gateway returns HTTP 404 for /api/bookings/internal/active-count.",
        estimated_cost=0.6,
        timeout_sec=3.0,
        cooldown_sec=30,
        metadata={"invariant_code": "INV-06", "expected_status": 404, "likelihood_status": "LIKELIHOOD_UNAVAILABLE"},
    ),
    ProbeDefinition(
        probe_code="probe_showtime_overlap",
        name="Featured Movie Showtime Overlap Check (INV-08)",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="HTTP_HEALTH",
        applicable_categories=("TEMPORAL_SCHEDULING_CONFLICT", "DATA_CONSISTENCY_VIOLATION"),
        purpose="Inspect public movie catalog showtimes for overlapping intervals on the same screen/date.",
        estimated_cost=1.2,
        timeout_sec=5.0,
        cooldown_sec=60,
        metadata={"invariant_code": "INV-08", "likelihood_status": "LIKELIHOOD_UNAVAILABLE"},
    ),
    ProbeDefinition(
        probe_code="probe_booking_reviews",
        name="Movie Reviews Bounds & Uniqueness Check (INV-09)",
        probe_kind="ADDITIONAL_TELEMETRY",
        adapter_type="HTTP_HEALTH",
        applicable_categories=("VALIDATION_GAP", "DATA_CONSISTENCY_VIOLATION"),
        purpose="Check public movie reviews API for rating bounds (1..5) and duplicate booking reviews.",
        estimated_cost=1.0,
        timeout_sec=5.0,
        cooldown_sec=60,
        metadata={"invariant_code": "INV-09", "likelihood_status": "LIKELIHOOD_UNAVAILABLE"},
    ),
)


@dataclass(frozen=True)
class MissingBehavioralProbeHint:
    invariant_code: str
    probe_code: str | None
    likelihood_status: str  # Always honest: "LIKELIHOOD_UNAVAILABLE" until Phase 11/12
    reason: str


def suggest_behavioral_probes(missing_invariant_codes: list[str]) -> list[MissingBehavioralProbeHint]:
    by_inv = {p.metadata.get("invariant_code"): p for p in BEHAVIORAL_DIAGNOSTIC_PROBES}
    hints: list[MissingBehavioralProbeHint] = []
    for code in missing_invariant_codes:
        p = by_inv.get(code)
        if p is not None:
            hints.append(
                MissingBehavioralProbeHint(
                    invariant_code=code,
                    probe_code=p.probe_code,
                    likelihood_status="LIKELIHOOD_UNAVAILABLE",
                    reason=f"Read-only probe '{p.probe_code}' available; empirical likelihood not yet calibrated.",
                )
            )
        else:
            hints.append(
                MissingBehavioralProbeHint(
                    invariant_code=code,
                    probe_code=None,
                    likelihood_status="LIKELIHOOD_UNAVAILABLE",
                    reason="Requires approved read-only DB view or additional telemetry instrumentation.",
                )
            )
    return hints
