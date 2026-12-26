from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import ensure_utc_iso


class RcaAnalyzeRequest(BaseModel):
    pre_minutes: int = Field(default=15, ge=1, le=120)
    incident_minutes: int = Field(default=15, ge=1, le=120)
    post_minutes: int = Field(default=5, ge=0, le=60)
    mode: Literal["ONLINE", "RETROSPECTIVE"] = "ONLINE"
    max_hops: int = Field(default=2, ge=0, le=4)


class RootCauseCandidateDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    candidate_id: int
    incident_id: int
    service_id: int | None
    service_name: str | None = None
    hop_distance: int | None = None
    is_dependency_only: bool = False
    belief_provenance: str = "HEURISTIC_SCORE"
    cause_code: str
    cause_category: str
    description: str
    rank_position: int
    raw_score: Decimal
    probability: Decimal | None
    evidence_coverage: Decimal
    causal_status: str
    is_symptom_location: bool
    is_tied: bool
    score_breakdown: dict[str, Any]
    supporting_evidence_json: list[dict[str, Any]]
    contradicting_evidence_json: list[dict[str, Any]]
    missing_evidence_json: list[dict[str, Any]]
    unresolved_questions_json: list[str]
    iteration_no: int
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class RcaAnalysisDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    analysis_id: str
    incident_id: int
    iteration_no: int
    analysis_status: str
    graph_version: str
    ranking_version: str
    explanation_json: dict[str, Any]
    timings_json: dict[str, Any]
    created_by: str
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return ensure_utc_iso(v)


class RcaFullResponse(BaseModel):
    analysis: RcaAnalysisDto
    candidates: list[RootCauseCandidateDto]
