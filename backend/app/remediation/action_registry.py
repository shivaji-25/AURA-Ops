from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ExecutionMode(StrEnum):
    SIMULATION_ONLY = "SIMULATION_ONLY"


class Reversibility(StrEnum):
    REVERSIBLE = "REVERSIBLE"
    PARTIALLY_REVERSIBLE = "PARTIALLY_REVERSIBLE"
    IRREVERSIBLE = "IRREVERSIBLE"


@dataclass(frozen=True)
class RecoveryActionDef:
    """Declarative, simulation-only recovery action (NEVER linked to shell commands)."""

    action_code: str
    name: str
    description: str
    applicable_categories: tuple[str, ...]
    applicable_service_types: tuple[str, ...]
    risk_level: str  # "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"
    reversibility: Reversibility
    expected_effect: str
    approval_required: bool
    max_blast_radius_nodes: int
    verification_criteria: tuple[str, ...]
    rollback_action_code: str | None
    timeout_sec: int = 30
    cooldown_sec: int = 300
    execution_mode: ExecutionMode = ExecutionMode.SIMULATION_ONLY
    version: int = 1
    is_enabled: bool = True

    def validate(self) -> None:
        if self.execution_mode != ExecutionMode.SIMULATION_ONLY:
            raise ValueError(f"Action '{self.action_code}' must be SIMULATION_ONLY in Phase 9.")
        if self.risk_level not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            raise ValueError(f"Invalid risk_level '{self.risk_level}' for '{self.action_code}'.")
        if self.timeout_sec <= 0 or self.cooldown_sec < 0:
            raise ValueError(f"Invalid timing bounds for '{self.action_code}'.")


DEFAULT_RECOVERY_ACTIONS: tuple[RecoveryActionDef, ...] = (
    RecoveryActionDef(
        action_code="SIMULATE_SERVICE_RESTART",
        name="Simulate Controlled Service Restart",
        description="Simulate graceful restart of a single microservice container (no real container touched).",
        applicable_categories=("SERVICE_UNAVAILABLE", "MEMORY_PRESSURE", "APP_EXCEPTION"),
        applicable_service_types=("MICROSERVICE", "GATEWAY"),
        risk_level="MEDIUM",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Clears transient heap/thread stalls and restores service UP state in simulation.",
        approval_required=True,
        max_blast_radius_nodes=8,
        verification_criteria=("service_up == 1", "error_rate_below_baseline", "invariants_checked"),
        rollback_action_code="ESCALATE_TO_OPERATOR",
    ),
    RecoveryActionDef(
        action_code="SIMULATE_TRAFFIC_ISOLATION",
        name="Simulate Dependency / Route Isolation",
        description="Simulate temporary isolation of a degraded dependency route to limit cascade impact.",
        applicable_categories=("DEPENDENCY_FAILURE", "DOWNSTREAM_LATENCY", "NETWORK_DELAY"),
        applicable_service_types=("GATEWAY", "MICROSERVICE"),
        risk_level="MEDIUM",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Prevents cascading timeouts on upstream callers in simulation.",
        approval_required=True,
        max_blast_radius_nodes=5,
        verification_criteria=("upstream_latency_stable", "error_rate_below_baseline"),
        rollback_action_code="SIMULATE_CONFIGURATION_ROLLBACK",
    ),
    RecoveryActionDef(
        action_code="SIMULATE_RESOURCE_ADJUSTMENT",
        name="Simulate Resource / Workload Investigation",
        description="Recommend simulated CPU/heap capacity tuning and workload inspection.",
        applicable_categories=("CPU_SATURATION", "EXCESSIVE_LOAD", "MEMORY_PRESSURE"),
        applicable_service_types=("MICROSERVICE", "GATEWAY"),
        risk_level="LOW",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Reduces simulated saturation headroom pressure.",
        approval_required=False,
        max_blast_radius_nodes=3,
        verification_criteria=("cpu_below_warning", "latency_stable"),
        rollback_action_code="SIMULATE_CONFIGURATION_ROLLBACK",
    ),
    RecoveryActionDef(
        action_code="SIMULATE_CONNECTION_RECOVERY",
        name="Simulate DB Connection Pool Recovery",
        description="Simulate HikariCP connection-pool drain and query timeout investigation.",
        applicable_categories=("DB_POOL_EXHAUSTION", "SLOW_DATABASE"),
        applicable_service_types=("MICROSERVICE",),
        risk_level="MEDIUM",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Relieves simulated connection pool exhaustion.",
        approval_required=True,
        max_blast_radius_nodes=4,
        verification_criteria=("db_pool_utilization_normal", "latency_stable"),
        rollback_action_code="ESCALATE_TO_OPERATOR",
    ),
    RecoveryActionDef(
        action_code="SIMULATE_CONFIGURATION_ROLLBACK",
        name="Simulate Configuration Rollback",
        description="Simulate reverting a recent configuration change to last-known-good baseline.",
        applicable_categories=("CONFIG_INTEGRITY_VIOLATION", "AUTHORIZATION_POLICY_BYPASS"),
        applicable_service_types=("GATEWAY", "MICROSERVICE"),
        risk_level="MEDIUM",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Restores previous validated policy/config baseline in simulation.",
        approval_required=True,
        max_blast_radius_nodes=5,
        verification_criteria=("invariants_checked", "service_up == 1"),
        rollback_action_code="ESCALATE_TO_OPERATOR",
    ),
    RecoveryActionDef(
        action_code="RECOMMEND_MANUAL_INVESTIGATION",
        name="Recommend Manual Operator Investigation",
        description="Advisory-only recommendation for slow queries, payment inconsistencies, or ambiguous data defects.",
        applicable_categories=("SLOW_DATABASE", "DATA_CONSISTENCY_VIOLATION", "CROSS_SERVICE_TX_MISMATCH", "SETTLEMENT_OVERPAYMENT_RISK"),
        applicable_service_types=("MICROSERVICE", "GATEWAY", "DATABASE", "FRONTEND"),
        risk_level="LOW",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Produces safe investigation checklist without mutating state.",
        approval_required=False,
        max_blast_radius_nodes=10,
        verification_criteria=("operator_acknowledged",),
        rollback_action_code=None,
    ),
    RecoveryActionDef(
        action_code="ESCALATE_TO_OPERATOR",
        name="Escalate to Human Operator",
        description="Escalate high-risk, irreversible, payment/refund, or duplicate-booking incidents for manual handling.",
        applicable_categories=("TX_ROLLBACK_STATE_LOSS", "CROSS_SERVICE_TX_MISMATCH", "DATA_CONSISTENCY_VIOLATION", "UNKNOWN_CAUSE"),
        applicable_service_types=("MICROSERVICE", "GATEWAY", "DATABASE", "FRONTEND"),
        risk_level="HIGH",
        reversibility=Reversibility.IRREVERSIBLE,
        expected_effect="Transfers ownership cleanly to human on-call operator.",
        approval_required=True,
        max_blast_radius_nodes=20,
        verification_criteria=("operator_acknowledged",),
        rollback_action_code=None,
    ),
    RecoveryActionDef(
        action_code="COLLECT_ADDITIONAL_EVIDENCE",
        name="Collect Additional Read-Only Evidence",
        description="Defer remediation until Phase 7 active observability reduces diagnostic uncertainty.",
        applicable_categories=("UNKNOWN_CAUSE",),
        applicable_service_types=("MICROSERVICE", "GATEWAY", "DATABASE", "FRONTEND"),
        risk_level="LOW",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Reduces uncertainty before proposing any recovery action.",
        approval_required=False,
        max_blast_radius_nodes=10,
        verification_criteria=("entropy_reduced_or_operator_review",),
        rollback_action_code=None,
    ),
    RecoveryActionDef(
        action_code="NO_ACTION",
        name="No Action Required",
        description="No remediation justified based on current evidence.",
        applicable_categories=(),
        applicable_service_types=("MICROSERVICE", "GATEWAY", "DATABASE", "FRONTEND"),
        risk_level="LOW",
        reversibility=Reversibility.REVERSIBLE,
        expected_effect="Preserves current state unchanged.",
        approval_required=False,
        max_blast_radius_nodes=0,
        verification_criteria=("status_monitored",),
        rollback_action_code=None,
    ),
)


class RecoveryActionRegistry:
    def __init__(self, actions: list[RecoveryActionDef] | None = None) -> None:
        self._by_code: dict[str, RecoveryActionDef] = {}
        for act in actions if actions is not None else list(DEFAULT_RECOVERY_ACTIONS):
            self.register(act)

    def register(self, action: RecoveryActionDef) -> None:
        action.validate()
        if action.action_code in self._by_code:
            raise ValueError(f"Duplicate action_code '{action.action_code}'.")
        self._by_code[action.action_code] = action

    def get(self, action_code: str) -> RecoveryActionDef | None:
        return self._by_code.get(action_code)

    def list_all(self, *, enabled_only: bool = False) -> list[RecoveryActionDef]:
        items = list(self._by_code.values())
        return [x for x in items if x.is_enabled] if enabled_only else items
