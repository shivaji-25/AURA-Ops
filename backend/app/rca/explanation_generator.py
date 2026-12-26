from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .incident_analyzer import IncidentContext
from .ranking_engine import RankedCandidate


def build_rca_explanation(
    *,
    analysis_id: str,
    context: IncidentContext,
    window_start: datetime,
    window_end: datetime,
    window_mode: str,
    analysis_status: str,
    ranking_version: str,
    graph_version: str,
    ranked_candidates: list[RankedCandidate],
    dependency_paths: dict[str, list[list[str]]],
    limitations: list[str],
) -> dict[str, Any]:
    """Build deterministic evidence-supported explanation separating facts from hypotheses."""
    observed_facts: list[str] = [
        f"Incident {context.incident_key} ({context.source}) affects: {', '.join(context.affected_services) or 'unspecified'}."
    ]
    for a in context.anomalies:
        observed_facts.append(
            f"Anomaly #{a['anomaly_id']}: {a['detector_name']} flagged {a['service_name']}.{a['metric_or_event_key']}={a['observed_value']}"
        )

    correlations: list[str] = []
    hypotheses: list[str] = []
    unresolved_questions: list[str] = []

    for cand in ranked_candidates[:5]:
        if cand.supporting_count > 0:
            correlations.append(
                f"{cand.candidate_code} has {cand.supporting_count} supporting, "
                f"{cand.contradicting_count} contradicting, and {cand.missing_count} missing evidence item(s)."
            )
        hypotheses.append(
            f"Rank #{cand.rank_position}: {cand.candidate_code} (score={cand.raw_score}, coverage={cand.evidence_coverage})"
        )
        unresolved_questions.extend(cand.unresolved_questions)

    return {
        "analysis_id": analysis_id,
        "incident_id": context.incident_id,
        "incident_key": context.incident_key,
        "incident_source": context.source,
        "analysis_status": analysis_status,
        "affected_services": context.affected_services,
        "observation_window": {
            "start_utc": window_start.isoformat(),
            "end_utc": window_end.isoformat(),
            "mode": window_mode,
        },
        "anomalies_analyzed": len(context.anomalies),
        "detector_disagreements": context.detector_disagreements,
        "dependency_paths": dependency_paths,
        "claims": {
            "OBSERVED_FACT": observed_facts,
            "CORRELATION": correlations,
            "HYPOTHESIS": hypotheses,
            "EXPERIMENTALLY_VALIDATED_CAUSE": [],  # Never set in Phase 6 without fault-injection ground truth
        },
        "limitations": limitations,
        "unresolved_diagnostic_questions": list(dict.fromkeys(unresolved_questions))[:15],
        "graph_version": graph_version,
        "ranking_algorithm_version": ranking_version,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
