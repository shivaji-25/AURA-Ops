from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ActiveDiagEvalMetrics:
    strategy: str
    total_sessions: int
    avg_probes: float | None
    avg_cost: float | None
    avg_entropy_reduction: float | None
    brier_score: float | None
    unresolved_rate: float | None


def compute_brier_score(beliefs: Mapping[str, float], ground_truth_code: str) -> float:
    """Multi-class Brier score (lower is better; 0.0 is perfect calibration)."""
    return sum(((p - (1.0 if k == ground_truth_code else 0.0)) ** 2) for k, p in beliefs.items())


def summarize_diagnostic_strategy(
    *,
    strategy: str,
    sessions: list[dict],
) -> ActiveDiagEvalMetrics:
    """Aggregate research comparison metrics across labelled/unlabelled diagnostic sessions."""
    n = len(sessions)
    if n == 0:
        return ActiveDiagEvalMetrics(strategy, 0, None, None, None, None, None)
    avg_p = round(sum(s.get("probe_count", 0) for s in sessions) / n, 4)
    avg_c = round(sum(s.get("cost_spent", 0.0) for s in sessions) / n, 4)
    avg_dr = round(sum(s.get("entropy_reduction", 0.0) for s in sessions) / n, 4)
    unres = round(sum(1 for s in sessions if s.get("unresolved", False)) / n, 4)

    labeled = [s for s in sessions if s.get("ground_truth") is not None and s.get("beliefs")]
    brier = (
        round(sum(compute_brier_score(s["beliefs"], s["ground_truth"]) for s in labeled) / len(labeled), 6)
        if labeled
        else None
    )
    return ActiveDiagEvalMetrics(strategy, n, avg_p, avg_c, avg_dr, brier, unres)
