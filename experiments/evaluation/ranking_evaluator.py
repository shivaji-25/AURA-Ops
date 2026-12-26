from __future__ import annotations

from typing import Any, Mapping


def compute_tie_aware_rank(
    ranked_candidates: list[dict[str, Any]],
    *,
    ground_truth_fault: str,
    ground_truth_service: str,
) -> float | None:
    """Compute exact fractional (mid-rank) position for the true (fault, service) pair.

    Returns `None` honestly if the true pair is absent from the candidate list
    or if only `UNKNOWN_CAUSE` was returned — NEVER fabricates rank=1.
    """
    if not ranked_candidates or ground_truth_fault == "NORMAL_BASELINE":
        return None

    # Ignore UNKNOWN_CAUSE placeholder unless ground truth itself is UNKNOWN_CAUSE
    non_unknown = [
        c for c in ranked_candidates
        if c.get("cause_category") != "UNKNOWN_CAUSE" or ground_truth_fault == "UNKNOWN_CAUSE"
    ]
    if not non_unknown:
        return None

    # Group strictly by raw_score descending to handle ties accurately regardless of label order
    sorted_items = sorted(non_unknown, key=lambda c: -float(c.get("raw_score", 0.0)))
    idx = 0
    while idx < len(sorted_items):
        score = float(sorted_items[idx].get("raw_score", 0.0))
        end = idx + 1
        while end < len(sorted_items) and float(sorted_items[end].get("raw_score", 0.0)) == score:
            end += 1
        group = sorted_items[idx:end]
        for item in group:
            if (
                str(item.get("cause_category")) == ground_truth_fault
                and str(item.get("service_name")) == ground_truth_service
            ):
                # Mid-rank across the tied band (1-based: e.g. 2 items tied at 1st -> 1.5)
                return round(((idx + 1) + end) / 2.0, 4)
        idx = end
    return None


def rank_belief_distribution(
    beliefs: Mapping[str, float],
    *,
    ground_truth_fault: str,
    ground_truth_service: str,
) -> float | None:
    """Compute tie-aware fractional rank inside a belief distribution P(C | E)."""
    if not beliefs or ground_truth_fault == "NORMAL_BASELINE":
        return None
    target_key = f"{ground_truth_fault}:{ground_truth_service}"
    if target_key not in beliefs:
        return None

    items = sorted(beliefs.items(), key=lambda kv: -round(float(kv[1]), 9))
    idx = 0
    while idx < len(items):
        val = round(float(items[idx][1]), 9)
        end = idx + 1
        while end < len(items) and round(float(items[end][1]), 9) == val:
            end += 1
        if any(k == target_key for k, _ in items[idx:end]):
            return round(((idx + 1) + end) / 2.0, 4)
        idx = end
    return None
