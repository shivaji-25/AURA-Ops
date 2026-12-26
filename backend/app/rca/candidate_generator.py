from __future__ import annotations

from dataclasses import dataclass

from ..invariants.rca_integration import invariant_cause_hint
from .dependency_graph import ServiceDependencyGraph
from .incident_analyzer import IncidentContext

DB_BACKED = frozenset({"auth-service", "catalog-service", "booking-service", "payment-service", "admin-service"})

# Behavioral symptom categories derived from Phase 8 invariant evaluations.
# Only instantiated when real InvariantEvaluation records exist in IncidentContext
# so historical operational-only incidents retain byte-identical candidate sets.
BEHAVIORAL_CATEGORY_DESCRIPTIONS: dict[str, str] = {
    "DATA_CONSISTENCY_VIOLATION": "Observed behavioral data/state consistency violation on {svc} (symptom — not a proven root cause).",
    "CROSS_SERVICE_TX_MISMATCH": "Observed cross-service payment/booking mismatch involving {svc} (symptom — not a proven root cause).",
    "TX_ROLLBACK_STATE_LOSS": "Observed transaction rollback/refund state-loss signature on {svc} (symptom — not a proven root cause).",
    "BUSINESS_RULE_VIOLATION": "Observed business-rule violation on {svc} (symptom — not a proven root cause).",
    "AUTHORIZATION_POLICY_BYPASS": "Observed authorization/internal-route isolation violation on {svc} (symptom — not a proven root cause).",
    "TEMPORAL_SCHEDULING_CONFLICT": "Observed temporal scheduling conflict on {svc} (symptom — not a proven root cause).",
    "VALIDATION_GAP": "Observed input/review validation anomaly on {svc} (symptom — not a proven root cause).",
    "SETTLEMENT_OVERPAYMENT_RISK": "Observed settlement overpayment signature on {svc} (symptom — not a proven root cause).",
    "CONFIG_INTEGRITY_VIOLATION": "Observed configuration/layout integrity violation on {svc} (symptom — not a proven root cause).",
}


@dataclass(frozen=True)
class CandidateHypothesis:
    candidate_code: str
    cause_category: str
    service_name: str
    description: str
    hop_distance: int
    is_symptom_location: bool
    required_evidence_types: tuple[str, ...]
    supporting_signals: tuple[str, ...]
    contradicting_signals: tuple[str, ...]


@dataclass(frozen=True)
class CandidateTemplate:
    cause_category: str
    description_tpl: str
    allowed_types: tuple[str, ...]
    required_db: bool
    required_downstream: bool
    required_evidence_types: tuple[str, ...]
    supporting_signals: tuple[str, ...]
    contradicting_signals: tuple[str, ...]


CANDIDATE_TEMPLATES: list[CandidateTemplate] = [
    CandidateTemplate(
        cause_category="CPU_SATURATION",
        description_tpl="High CPU utilization on {svc} may degrade request scheduling and latency.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("METRIC",),
        supporting_signals=("CPU_SATURATION", "RESOURCE_EXHAUSTION"),
        contradicting_signals=("CPU_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="MEMORY_PRESSURE",
        description_tpl="Elevated JVM heap memory pressure on {svc} may trigger GC pauses or OOM errors.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("METRIC",),
        supporting_signals=("MEMORY_PRESSURE", "RESOURCE_EXHAUSTION"),
        contradicting_signals=("MEMORY_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="DB_POOL_EXHAUSTION",
        description_tpl="HikariCP database connection-pool saturation on {svc}.",
        allowed_types=("MICROSERVICE",),
        required_db=True,
        required_downstream=False,
        required_evidence_types=("METRIC", "LOG"),
        supporting_signals=("DB_POOL_SATURATION", "DB_EXCEPTION"),
        contradicting_signals=("DB_POOL_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="SLOW_DATABASE",
        description_tpl="Slow SQL/JDBC operations affecting {svc}.",
        allowed_types=("MICROSERVICE", "DATABASE"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("TRACE", "LOG"),
        supporting_signals=("SLOW_DB_TRACE", "DB_EXCEPTION"),
        contradicting_signals=("DB_TRACE_FAST",),
    ),
    CandidateTemplate(
        cause_category="DOWNSTREAM_LATENCY",
        description_tpl="Elevated downstream dependency latency experienced by {svc}.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=True,
        required_evidence_types=("TRACE", "METRIC"),
        supporting_signals=("LATENCY_ELEVATION", "DOWNSTREAM_SLOW_TRACE", "CONNECTION_TIMEOUT"),
        contradicting_signals=("LATENCY_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="SERVICE_UNAVAILABLE",
        description_tpl="Service {svc} is unreachable or failing availability checks.",
        allowed_types=("GATEWAY", "MICROSERVICE", "DATABASE", "FRONTEND"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("METRIC", "LOG"),
        supporting_signals=("SERVICE_DOWN", "DEPENDENCY_FAILURE"),
        contradicting_signals=("SERVICE_UP",),
    ),
    CandidateTemplate(
        cause_category="NETWORK_DELAY",
        description_tpl="Network delay or connection timeouts along calls involving {svc}.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=True,
        required_evidence_types=("LOG", "TRACE"),
        supporting_signals=("CONNECTION_TIMEOUT", "DOWNSTREAM_SLOW_TRACE"),
        contradicting_signals=("TRACE_FAST",),
    ),
    CandidateTemplate(
        cause_category="APP_EXCEPTION",
        description_tpl="Unhandled application exceptions or HTTP 5xx errors inside {svc}.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("LOG", "METRIC"),
        supporting_signals=("APP_EXCEPTION", "HTTP_ERROR", "ERROR_RATE_ELEVATION"),
        contradicting_signals=("ERROR_RATE_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="EXCESSIVE_LOAD",
        description_tpl="Unusually high request volume arriving at {svc}.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=False,
        required_evidence_types=("METRIC",),
        supporting_signals=("ABNORMAL_TRAFFIC", "THREAD_PRESSURE"),
        contradicting_signals=("TRAFFIC_NORMAL",),
    ),
    CandidateTemplate(
        cause_category="DEPENDENCY_FAILURE",
        description_tpl="Upstream/downstream dependency communication failure on {svc}.",
        allowed_types=("GATEWAY", "MICROSERVICE"),
        required_db=False,
        required_downstream=True,
        required_evidence_types=("LOG", "TRACE"),
        supporting_signals=("DEPENDENCY_FAILURE", "TRACE_ERROR"),
        contradicting_signals=("ERROR_RATE_NORMAL",),
    ),
]


class CandidateGenerator:
    """Generates relevant root-cause hypotheses from incident context and dependency graph."""

    def __init__(self, graph: ServiceDependencyGraph) -> None:
        self.graph = graph

    def generate(self, context: IncidentContext, *, max_hops: int = 2) -> list[CandidateHypothesis]:
        scope_hops: dict[str, int] = {}
        for svc in context.affected_services:
            scope_hops[svc] = 0
            for dep, hop in self.graph.downstream_dependencies(svc, max_hops=max_hops).items():
                if dep not in scope_hops or hop < scope_hops[dep]:
                    scope_hops[dep] = hop

        hypotheses: list[CandidateHypothesis] = []
        for svc_name, hop in sorted(scope_hops.items(), key=lambda x: (x[1], x[0])):
            if svc_name not in self.graph.graph:
                continue
            node_data = self.graph.graph.nodes[svc_name]
            svc_type = str(node_data.get("service_type", "MICROSERVICE"))
            has_downstream = len(self.graph.downstream_dependencies(svc_name, max_hops=1)) > 0

            for tpl in CANDIDATE_TEMPLATES:
                if svc_type not in tpl.allowed_types:
                    continue
                if tpl.required_db and svc_name not in DB_BACKED:
                    continue
                if tpl.required_downstream and not has_downstream:
                    continue
                hypotheses.append(
                    CandidateHypothesis(
                        candidate_code=f"{tpl.cause_category}:{svc_name}",
                        cause_category=tpl.cause_category,
                        service_name=svc_name,
                        description=tpl.description_tpl.format(svc=svc_name),
                        hop_distance=hop,
                        is_symptom_location=(hop == 0),
                        required_evidence_types=tpl.required_evidence_types,
                        supporting_signals=tpl.supporting_signals,
                        contradicting_signals=tpl.contradicting_signals,
                    )
                )

        # Add behavioral symptom hypotheses ONLY when real InvariantEvaluation records exist.
        seen_cand_codes = {h.candidate_code for h in hypotheses}
        for inv_row in context.invariant_evaluations:
            code = str(inv_row.get("invariant_code", ""))
            svc_name = str(inv_row.get("service_name", ""))
            if not code or not svc_name:
                continue
            cat = invariant_cause_hint(code)
            if cat == "UNKNOWN_CAUSE":
                continue
            cand_code = f"{cat}:{svc_name}"
            if cand_code in seen_cand_codes:
                continue
            seen_cand_codes.add(cand_code)
            hop = scope_hops.get(svc_name, 0)
            desc_tpl = BEHAVIORAL_CATEGORY_DESCRIPTIONS.get(
                cat, "Observed behavioral invariant violation involving {svc} (symptom — not a proven root cause)."
            )
            hypotheses.append(
                CandidateHypothesis(
                    candidate_code=cand_code,
                    cause_category=cat,
                    service_name=svc_name,
                    description=desc_tpl.format(svc=svc_name),
                    hop_distance=hop,
                    is_symptom_location=True,
                    required_evidence_types=("INVARIANT",),
                    supporting_signals=(cat, code),
                    contradicting_signals=(),
                )
            )

        # Always include UNKNOWN_CAUSE fallback so insufficient evidence is never forced into a wrong blame.
        primary = context.primary_service_name or (context.affected_services[0] if context.affected_services else "system")
        hypotheses.append(
            CandidateHypothesis(
                candidate_code=f"UNKNOWN_CAUSE:{primary}",
                cause_category="UNKNOWN_CAUSE",
                service_name=primary,
                description="Insufficient or ambiguous evidence to attribute a specific root cause.",
                hop_distance=0,
                is_symptom_location=True,
                required_evidence_types=(),
                supporting_signals=(),
                contradicting_signals=(),
            )
        )
        return hypotheses
