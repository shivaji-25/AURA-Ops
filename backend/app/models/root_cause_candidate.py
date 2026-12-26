from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class RcaAnalysis(Base):
    """Versioned RCA run header preserving complete historical diagnoses."""

    __tablename__ = "rca_analyses"
    __table_args__ = (
        UniqueConstraint("analysis_id", name="uk_rca_analysis_id"),
        UniqueConstraint("incident_id", "iteration_no", name="uk_rca_incident_iter"),
        Index("idx_rca_analyses_incident_time", "incident_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    analysis_id: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )
    iteration_no: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED")
    graph_version: Mapped[str] = mapped_column(String(32), nullable=False)
    ranking_version: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    timings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    candidates: Mapped[list["RootCauseCandidate"]] = relationship(
        "RootCauseCandidate", back_populates="analysis", cascade="all, delete-orphan"
    )


class RootCauseCandidate(Base):
    """Ranked root-cause hypothesis per RCA iteration (DATA_MODEL.md §2.5)."""

    __tablename__ = "root_cause_candidates"
    __table_args__ = (
        UniqueConstraint("incident_id", "iteration_no", "cause_code", name="uk_rcc_iter"),
        Index("idx_rcc_incident_iter", "incident_id", "iteration_no", "rank_position"),
    )

    candidate_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    analysis_ref_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("rca_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )
    service_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="SET NULL"),
        nullable=True,
    )
    cause_code: Mapped[str] = mapped_column(String(128), nullable=False)
    cause_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    rank_position: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_score: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 5), nullable=True)  # Deferred to Phase 7
    evidence_coverage: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("0"))
    causal_status: Mapped[str] = mapped_column(String(32), nullable=False, default="CORRELATED")
    is_symptom_location: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_tied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    supporting_evidence_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    contradicting_evidence_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    missing_evidence_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    unresolved_questions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    iteration_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    analysis = relationship("RcaAnalysis", back_populates="candidates")
    service = relationship("Service")
