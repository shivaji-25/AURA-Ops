from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.base import Base, PK_BIGINT, UTC_DATETIME, utc_now_naive


class Service(Base):
    """Canonical registry of monitored MyCineBook components."""

    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("name", name="uk_services_name"),
        Index("idx_services_tier", "criticality_tier"),
    )

    service_id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    service_type: Mapped[str] = mapped_column(String(24), nullable=False)
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gateway_route: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_internal_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    criticality_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    dependency_names: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    telemetry_sources: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    health_status: Mapped[str] = mapped_column(String(16), nullable=False, default="UNKNOWN")
    last_seen_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False, default=utc_now_naive)

    incidents: Mapped[list["Incident"]] = relationship("Incident", back_populates="primary_service")
