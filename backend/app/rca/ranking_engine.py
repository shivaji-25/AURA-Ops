from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .evidence_evaluator import CandidateEvidenceBundle

# Reliability weights (explicitly initial research assumptions, NOT calibrated probabilities!)
SOURCE_WEIGHTS: dict[str, float] = {
    "TRACE": 1.0,
    "METRIC": 0.9,
    "LOG": 0.85,
    "ANOMALY": 0.8,
    "INVARIANT": 0.75,  # Symptom-only behavioral signal; never weighted above direct traces/metrics
}


@dataclass(frozen=True)
class RankingWeights:
    supporting: float = 1.0
    contradicting: float = 0.7
    dependency_proximity: float = 0.5
    temporal_relevance: float = 0.3


@dataclass(frozen=True)
class RankedCandidate:
    rank_position: int
    candidate_code: str
    cause_category: str
    service_name: str
    description: str
    raw_score: float
    evidence_coverage: float
    causal_status: str  # Always "CORRELATED" in Phase 6 (never EXPERIMENTALLY_VALIDATED!)
    is_symptom_location: bool
    score_breakdown: dict[str, Any]
    supporting_count: int
    contradicting_count: int
    missing_count: int
    neutral_count: int
    supporting_evidence: list[dict[str, Any]]
    contradicting_evidence: list[dict[str, Any]]
    missing_evidence: list[dict[str, Any]]
    unresolved_questions: list[str]
    is_tied: bool = False


class RankingEngine:
    """Deterministic, interpretable heuristic candidate ranking engine.

    `include_invariants=False` preserves the exact historical `ranker-v1.0` baseline.
    `include_invariants=True` enables `ranker-v1.1`, adding symptom-only Phase 8
    behavioral invariant evidence without dropping `ranker-v1.0` comparison support.

    NOTE: Relative ranking scores are NOT calibrated probabilities.
    """

    def __init__(self, weights: RankingWeights | None = None, *, include_invariants: bool = False) -> None:
        self.weights = weights or RankingWeights()
        self.include_invariants = include_invariants
        self.version = "ranker-v1.1" if include_invariants else "ranker-v1.0"

    def rank(self, bundles: list[CandidateEvidenceBundle]) -> tuple[str, list[RankedCandidate]]:
        scored: list[tuple[CandidateEvidenceBundle, float, dict[str, Any]]] = []
        any_supporting = False

        for b in bundles:
            if b.candidate.cause_category == "UNKNOWN_CAUSE":
                continue
            sup_items = b.supporting if self.include_invariants else [e for e in b.supporting if e.evidence_type != "INVARIANT"]
            con_items = b.contradicting if self.include_invariants else [e for e in b.contradicting if e.evidence_type != "INVARIANT"]
            sup_score = sum(SOURCE_WEIGHTS.get(e.evidence_type, 0.5) for e in sup_items)
            con_score = sum(SOURCE_WEIGHTS.get(e.evidence_type, 0.5) for e in con_items)
            dep_score = 1.0 if b.candidate.hop_distance == 0 else (1.0 / (1.0 + b.candidate.hop_distance))
            temp_score = (
                sum(e.temporal_relevance for e in sup_items) / len(sup_items)
                if sup_items
                else 0.0
            )
            if sup_items:
                any_supporting = True

            raw = (
                self.weights.supporting * sup_score
                - self.weights.contradicting * con_score
                + self.weights.dependency_proximity * dep_score
                + self.weights.temporal_relevance * temp_score
            )
            raw_rounded = round(raw, 4)
            breakdown = {
                "supporting_component": round(self.weights.supporting * sup_score, 4),
                "contradicting_component": round(-self.weights.contradicting * con_score, 4),
                "dependency_component": round(self.weights.dependency_proximity * dep_score, 4),
                "temporal_component": round(self.weights.temporal_relevance * temp_score, 4),
                "hop_distance": b.candidate.hop_distance,
                "ranking_version": self.version,
                "invariant_evidence_included": self.include_invariants,
                "behavioral_symptom_only": any(e.evidence_type == "INVARIANT" for e in sup_items + con_items),
                "weights": {
                    "w_supporting": self.weights.supporting,
                    "w_contradicting": self.weights.contradicting,
                    "w_dependency": self.weights.dependency_proximity,
                    "w_temporal": self.weights.temporal_relevance,
                },
            }
            scored.append((b, raw_rounded, breakdown))

        # Sort deterministically: score desc, coverage desc, cause_code asc, service asc
        scored.sort(key=lambda x: (-x[1], -x[0].evidence_coverage, x[0].candidate.cause_category, x[0].candidate.service_name))

        status = "COMPLETED" if any_supporting else "INSUFFICIENT_EVIDENCE"
        ranked: list[RankedCandidate] = []
        for idx, (b, score, breakdown) in enumerate(scored):
            b_sup = b.supporting if self.include_invariants else [e for e in b.supporting if e.evidence_type != "INVARIANT"]
            b_con = b.contradicting if self.include_invariants else [e for e in b.contradicting if e.evidence_type != "INVARIANT"]
            prev_score = scored[idx - 1][1] if idx > 0 else None
            next_score = scored[idx + 1][1] if idx + 1 < len(scored) else None
            tied = (prev_score is not None and score == prev_score) or (next_score is not None and score == next_score)
            rank_pos = ranked[-1].rank_position if (prev_score is not None and score == prev_score) else (idx + 1)
            ranked.append(
                RankedCandidate(
                    rank_position=rank_pos,
                    candidate_code=b.candidate.candidate_code,
                    cause_category=b.candidate.cause_category,
                    service_name=b.candidate.service_name,
                    description=b.candidate.description,
                    raw_score=score,
                    evidence_coverage=b.evidence_coverage,
                    causal_status="CORRELATED",
                    is_symptom_location=b.candidate.is_symptom_location,
                    score_breakdown=breakdown,
                    supporting_count=len(b_sup),
                    contradicting_count=len(b_con),
                    missing_count=len(b.missing),
                    neutral_count=len(b.neutral),
                    supporting_evidence=[_serialize_ev(e) for e in b_sup],
                    contradicting_evidence=[_serialize_ev(e) for e in b_con],
                    missing_evidence=[_serialize_ev(e) for e in b.missing],
                    unresolved_questions=list(b.unresolved_questions),
                    is_tied=tied,
                )
            )

        # Always append UNKNOWN_CAUSE fallback explicitly when evidence is insufficient
        unknown_bundles = [b for b in bundles if b.candidate.cause_category == "UNKNOWN_CAUSE"]
        if unknown_bundles and (not any_supporting):
            ub = unknown_bundles[0]
            ranked.insert(
                0,
                RankedCandidate(
                    rank_position=1,
                    candidate_code=ub.candidate.candidate_code,
                    cause_category="UNKNOWN_CAUSE",
                    service_name=ub.candidate.service_name,
                    description=ub.candidate.description,
                    raw_score=0.0,
                    evidence_coverage=0.0,
                    causal_status="CORRELATED",
                    is_symptom_location=True,
                    score_breakdown={"note": "No candidate had supporting evidence within observation window."},
                    supporting_count=0,
                    contradicting_count=0,
                    missing_count=0,
                    neutral_count=0,
                    supporting_evidence=[],
                    contradicting_evidence=[],
                    missing_evidence=[],
                    unresolved_questions=["Collect active diagnostic probes in Phase 7 to disambiguate."],
                    is_tied=False,
                ),
            )

        return status, ranked


def _serialize_ev(e) -> dict[str, Any]:
    return {
        "evidence_type": e.evidence_type,
        "source_service": e.source_service,
        "rule_id": e.rule_id,
        "data_quality": e.data_quality,
        "explanation": e.explanation,
        "external_ref": e.external_ref,
        "observed_at": e.observed_at.isoformat() if e.observed_at else None,
        "is_symptom_only": bool(getattr(e, "is_symptom_only", False)),
    }
