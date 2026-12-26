from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import networkx as nx

# Logical database ownership verified in docs/CINEBOOK_SERVICE_INVENTORY.md
DB_SCHEMA_BY_SERVICE: dict[str, str] = {
    "auth-service": "cinebook_auth",
    "catalog-service": "cinebook_catalog",
    "booking-service": "cinebook_booking",
    "payment-service": "cinebook_payment",
    "admin-service": "cinebook_admin",
}


@dataclass(frozen=True)
class DependencyEdgeMeta:
    source: str
    target: str
    protocol: str
    auth_mode: str
    evidence_source: str
    relationship_kind: str  # "STATIC" | "RUNTIME_OBSERVED"
    verification_status: str  # "VERIFIED" | "OBSERVED"
    is_optional: bool = False
    logical_schema: str | None = None
    last_observed_at: datetime | None = None


class ServiceDependencyGraph:
    """Directed service dependency graph using NetworkX.

    Direction convention: edge ``A -> B`` means service **A calls / depends on B**.
    - Downstream traversal from A returns dependencies B that A relies on (potential root causes).
    - Upstream traversal from B returns callers A that rely on B (potential symptom locations).
    NOTE: Dependency relationships alone NEVER prove causation.
    """

    version = "graph-v1.0"

    def __init__(self) -> None:
        self.graph: nx.DiGraph = nx.DiGraph()
        self._build_verified_cinebook_graph()

    def _build_verified_cinebook_graph(self) -> None:
        from ..services.service_registry import VERIFIED_CINEBOOK_SERVICES, VERIFIED_GRAPH_EDGES

        for spec in VERIFIED_CINEBOOK_SERVICES:
            name = spec["name"]
            self.graph.add_node(
                name,
                service_type=spec["service_type"],
                port=spec["port"],
                criticality_tier=spec["criticality_tier"],
                is_internal_only=spec["is_internal_only"],
                logical_schema=DB_SCHEMA_BY_SERVICE.get(name),
            )

        for edge in VERIFIED_GRAPH_EDGES:
            schema = DB_SCHEMA_BY_SERVICE.get(edge.source) if edge.target == "mysql-db" else None
            self.graph.add_edge(
                edge.source,
                edge.target,
                protocol=edge.protocol,
                auth_mode=edge.auth_mode,
                evidence_source="static_repo_config",
                relationship_kind="STATIC",
                verification_status="VERIFIED",
                is_optional=edge.is_optional,
                logical_schema=schema,
                last_observed_at=None,
            )

    def record_runtime_edge(
        self,
        source: str,
        target: str,
        *,
        protocol: str = "HTTP",
        observed_at: datetime | None = None,
    ) -> None:
        """Annotate an edge as observed in real distributed traces (safe for unknown nodes)."""
        if source not in self.graph or target not in self.graph or source == target:
            return
        ts = observed_at or datetime.now(timezone.utc)
        if self.graph.has_edge(source, target):
            self.graph[source][target]["relationship_kind"] = "RUNTIME_OBSERVED"
            self.graph[source][target]["evidence_source"] = "static_and_tempo_trace"
            self.graph[source][target]["last_observed_at"] = ts
        else:
            self.graph.add_edge(
                source,
                target,
                protocol=protocol,
                auth_mode="UNKNOWN",
                evidence_source="tempo_trace",
                relationship_kind="RUNTIME_OBSERVED",
                verification_status="OBSERVED",
                is_optional=False,
                logical_schema=None,
                last_observed_at=ts,
            )

    def _bounded_bfs(self, start: str, *, direction: str, max_hops: int) -> dict[str, int]:
        if start not in self.graph or max_hops < 1:
            return {}
        visited: dict[str, int] = {start: 0}
        queue: deque[tuple[str, int]] = deque([(start, 0)])
        while queue:
            node, dist = queue.popleft()
            if dist >= max_hops:
                continue
            neighbors = self.graph.successors(node) if direction == "downstream" else self.graph.predecessors(node)
            for nb in neighbors:
                if nb not in visited:
                    visited[nb] = dist + 1
                    queue.append((nb, dist + 1))
        visited.pop(start, None)
        return visited

    def downstream_dependencies(self, service: str, *, max_hops: int = 3) -> dict[str, int]:
        """Return {dependency_service: hop_distance} reachable from ``service``."""
        return self._bounded_bfs(service, direction="downstream", max_hops=max_hops)

    def upstream_dependents(self, service: str, *, max_hops: int = 3) -> dict[str, int]:
        """Return {caller_service: hop_distance} that depend on ``service``."""
        return self._bounded_bfs(service, direction="upstream", max_hops=max_hops)

    def shared_dependencies(self, services: list[str], *, max_hops: int = 3) -> list[str]:
        if len(services) < 2:
            return []
        sets = [set(self.downstream_dependencies(s, max_hops=max_hops).keys()) for s in services if s in self.graph]
        if len(sets) < 2:
            return []
        return sorted(set.intersection(*sets))

    def detect_cycles(self) -> list[list[str]]:
        return [list(c) for c in nx.simple_cycles(self.graph)]

    def propagation_paths(self, symptom_service: str, candidate_service: str, *, max_hops: int = 4) -> list[list[str]]:
        """Return bounded cycle-free paths from ``symptom_service`` down to ``candidate_service``."""
        if symptom_service not in self.graph or candidate_service not in self.graph:
            return []
        if symptom_service == candidate_service:
            return [[symptom_service]]
        paths: list[list[str]] = []
        for path in nx.all_simple_paths(self.graph, source=symptom_service, target=candidate_service, cutoff=max_hops):
            paths.append(list(path))
            if len(paths) >= 5:
                break
        return paths

    def snapshot(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "node_count": self.graph.number_of_nodes(),
            "edge_count": self.graph.number_of_edges(),
            "cycles": self.detect_cycles(),
            "nodes": [
                {"name": n, **dict(data)}
                for n, data in sorted(self.graph.nodes(data=True))
            ],
            "edges": [
                {
                    "source": u,
                    "target": v,
                    **{
                        k: (val.isoformat() if isinstance(val, datetime) else val)
                        for k, val in data.items()
                    },
                }
                for u, v, data in sorted(self.graph.edges(data=True))
            ],
        }
