from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RcaEvalSummary:
    total_incidents: int
    labeled_incidents: int
    top1_accuracy: float | None
    top3_accuracy: float | None
    mrr: float | None
    avg_evidence_coverage: float | None
    unresolved_rate: float | None
    false_attribution_rate: float | None


def evaluate_rca_runs(
    runs: list[tuple[list[str], str | None, float, bool]],
) -> RcaEvalSummary:
    """Evaluate RCA outputs against ground-truth cause codes.

    Each tuple in ``runs`` is ``(ranked_candidate_codes, ground_truth_code_or_None, evidence_coverage, is_unresolved)``.
    Returns None for accuracy/MRR/false-attribution when no incidents carry ground-truth labels.
    """
    total = len(runs)
    if total == 0:
        return RcaEvalSummary(0, 0, None, None, None, None, None, None)

    avg_cov = round(sum(r[2] for r in runs) / total, 4)
    unresolved_rate = round(sum(1 for r in runs if r[3]) / total, 4)

    labeled = [r for r in runs if r[1] is not None]
    if not labeled:
        return RcaEvalSummary(total, 0, None, None, None, avg_cov, unresolved_rate, None)

    top1_hits = 0
    top3_hits = 0
    rr_sum = 0.0
    false_attr = 0

    for ranked, truth, _, is_unres in labeled:
        if truth in ranked:
            rank = ranked.index(truth) + 1
            if rank == 1:
                top1_hits += 1
            if rank <= 3:
                top3_hits += 1
            rr_sum += 1.0 / rank
        if not is_unres and ranked and ranked[0] != truth:
            false_attr += 1

    n = len(labeled)
    return RcaEvalSummary(
        total_incidents=total,
        labeled_incidents=n,
        top1_accuracy=round(top1_hits / n, 4),
        top3_accuracy=round(top3_hits / n, 4),
        mrr=round(rr_sum / n, 4),
        avg_evidence_coverage=avg_cov,
        unresolved_rate=unresolved_rate,
        false_attribution_rate=round(false_attr / n, 4),
    )
