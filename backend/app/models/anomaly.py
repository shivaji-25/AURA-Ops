from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class Anomaly(Base):
    """Detected metric/multivariate anomaly linked optionally to Incident & EvidenceReference."""

    __tablename__ = "anomalies"
    __table_args__ = (
        Index("idx_anomalies_service_time", "service_id", "detected_at"),
        Index("idx_anomalies_incident", "incident_id"),
        Index("idx_anomalies_dedup", "service_id", "metric_or_event_key", "detector_name", "detected_at"),
    )

    anomaly_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    service_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("services.service_id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("incidents.incident_id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("evidence_references.evidence_id", ondelete="SET NULL"),
        nullable=True,
    )
    signal_type: Mapped[str] = mapped_column(String(24), nullable=False, default="METRIC")
    metric_or_event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    detector_name: Mapped[str] = mapped_column(String(32), nullable=False)
    detector_version: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    baseline_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    expected_range: Mapped[str | None] = mapped_column(String(128), nullable=True)
    anomaly_score: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    configured_threshold: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    observation_window: Mapped[str] = mapped_column(String(16), nullable=False, default="30m")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    data_quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="VALID")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    external_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    detected_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    service = relationship("Service")
    incident = relationship("Incident")
    evidence = relationship("EvidenceReference")
