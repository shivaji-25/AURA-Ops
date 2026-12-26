from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.service import Service


class ServiceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(self) -> list[Service]:
        return list(self.db.scalars(select(Service).order_by(Service.service_id.asc())).all())

    def get_by_id(self, service_id: int) -> Service | None:
        return self.db.get(Service, service_id)

    def get_by_name(self, name: str) -> Service | None:
        return self.db.scalar(select(Service).where(Service.name == name))

    def upsert(
        self,
        *,
        name: str,
        service_type: str,
        port: int | None,
        gateway_route: str | None,
        is_internal_only: bool,
        criticality_tier: str,
        dependency_names: list[str],
        telemetry_sources: dict[str, Any],
    ) -> tuple[Service, bool]:
        existing = self.get_by_name(name)
        if existing is not None:
            existing.service_type = service_type
            existing.port = port
            existing.gateway_route = gateway_route
            existing.is_internal_only = is_internal_only
            existing.dependency_names = dependency_names
            existing.telemetry_sources = telemetry_sources
            self.db.flush()
            return existing, False

        service = Service(
            name=name,
            service_type=service_type,
            port=port,
            gateway_route=gateway_route,
            is_internal_only=is_internal_only,
            criticality_tier=criticality_tier,
            dependency_names=dependency_names,
            telemetry_sources=telemetry_sources,
            health_status="UNKNOWN",
        )
        self.db.add(service)
        self.db.flush()
        return service, True

    def update_health(self, service: Service, health_status: str, seen_at: datetime | None) -> Service:
        service.health_status = health_status
        if seen_at is not None:
            service.last_seen_at = seen_at
        self.db.flush()
        return service

    def update_metadata(
        self,
        service: Service,
        *,
        criticality_tier: str | None = None,
        is_internal_only: bool | None = None,
    ) -> Service:
        if criticality_tier is not None:
            service.criticality_tier = criticality_tier
        if is_internal_only is not None:
            service.is_internal_only = is_internal_only
        self.db.flush()
        return service
