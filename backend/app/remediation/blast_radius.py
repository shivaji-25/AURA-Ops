from __future__ import annotations

from dataclasses import dataclass

from ..rca.dependency_graph import ServiceDependencyGraph


@dataclass(frozen=True)
class BlastRadiusResult:
    status: str  # "BOUNDED" | "UNKNOWN_BLAST_RADIUS"
    target_service: str
    upstream_services: tuple[str, ...]
    downstream_services: tuple[str, ...]
    affected_count: int
    progressive_stages: tuple[str, ...]
    note: str


def analyze_blast_radius(
    graph: ServiceDependencyGraph | None,
    target_service: str,
    *,
    max_hops: int = 2,
) -> BlastRadiusResult:
    """Bounded, cycle-safe blast-radius analysis using Phase 6 NetworkX dependency graph."""
    if graph is None or target_service not in graph.graph:
        return BlastRadiusResult(
            status="UNKNOWN_BLAST_RADIUS",
            target_service=target_service,
            upstream_services=(),
            downstream_services=(),
            affected_count=0,
            progressive_stages=("MANUAL_REVIEW_REQUIRED",),
            note=f"Target '{target_service}' absent from dependency graph; manual review required.",
        )

    upstream = tuple(sorted(graph.upstream_dependents(target_service, max_hops=max_hops).keys()))
    downstream = tuple(sorted(graph.downstream_dependencies(target_service, max_hops=max_hops).keys()))
    affected = set(upstream) | set(downstream) | {target_service}

    return BlastRadiusResult(
        status="BOUNDED",
        target_service=target_service,
        upstream_services=upstream,
        downstream_services=downstream,
        affected_count=len(affected),
        progressive_stages=(
            "STAGE_1_SINGLE_TARGET_SIMULATION",
            "STAGE_2_VERIFICATION_CHECKPOINT",
            "STAGE_3_LIMITED_SCOPE_SIMULATION",
            "STAGE_4_FINAL_VERIFICATION",
        ),
        note=(
            f"Possible topology impact (NOT verified customer count): "
            f"{len(upstream)} upstream, {len(downstream)} downstream within {max_hops} hops."
        ),
    )
