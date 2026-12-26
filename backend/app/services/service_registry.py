from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..adapters import AdapterUnavailableError, PrometheusAdapter
from ..core.errors import AuraAppError
from ..database.base import utc_now_naive
from ..models.service import Service
from ..repositories.service_repo import ServiceRepository
from ..schemas.service import ServiceDetailDto, ServiceDto, ServiceGraphDto, ServiceGraphEdge

# Verified MyCineBook inventory (docs/CINEBOOK_SERVICE_INVENTORY.md & docs/TELEMETRY_INVENTORY.md)
VERIFIED_CINEBOOK_SERVICES: list[dict[str, Any]] = [
    {
        "name": "api-gateway",
        "service_type": "GATEWAY",
        "port": 8080,
        "gateway_route": "/*",
        "is_internal_only": False,
        "criticality_tier": "CRITICAL",
        "dependency_names": ["auth-service", "catalog-service", "booking-service", "payment-service", "admin-service"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="api-gateway"',
            "tempo": 'service.name="api-gateway"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "auth-service",
        "service_type": "MICROSERVICE",
        "port": 8081,
        "gateway_route": "/api/auth/**",
        "is_internal_only": False,
        "criticality_tier": "CRITICAL",
        "dependency_names": ["mysql-db"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="auth-service"',
            "tempo": 'service.name="auth-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "catalog-service",
        "service_type": "MICROSERVICE",
        "port": 8082,
        "gateway_route": "/api/catalog/**",
        "is_internal_only": False,
        "criticality_tier": "HIGH",
        "dependency_names": ["mysql-db", "booking-service"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="catalog-service"',
            "tempo": 'service.name="catalog-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "booking-service",
        "service_type": "MICROSERVICE",
        "port": 8083,
        "gateway_route": "/api/bookings/**",
        "is_internal_only": False,
        "criticality_tier": "CRITICAL",
        "dependency_names": ["mysql-db", "catalog-service", "notification-service"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="booking-service"',
            "tempo": 'service.name="booking-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "payment-service",
        "service_type": "MICROSERVICE",
        "port": 8084,
        "gateway_route": "/api/payments/**",
        "is_internal_only": False,
        "criticality_tier": "CRITICAL",
        "dependency_names": ["mysql-db", "booking-service"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="payment-service"',
            "tempo": 'service.name="payment-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "notification-service",
        "service_type": "MICROSERVICE",
        "port": 8085,
        "gateway_route": None,
        "is_internal_only": True,
        "criticality_tier": "MEDIUM",
        "dependency_names": [],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="notification-service"',
            "tempo": 'service.name="notification-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "admin-service",
        "service_type": "MICROSERVICE",
        "port": 8086,
        "gateway_route": "/api/admin/**",
        "is_internal_only": False,
        "criticality_tier": "MEDIUM",
        "dependency_names": ["mysql-db", "auth-service", "catalog-service", "booking-service"],
        "telemetry_sources": {
            "prometheus": "mycinebook-services",
            "loki": 'service="admin-service"',
            "tempo": 'service.name="admin-service"',
            "actuator_internal_port": 9091,
        },
    },
    {
        "name": "frontend",
        "service_type": "FRONTEND",
        "port": 80,
        "gateway_route": "/",
        "is_internal_only": False,
        "criticality_tier": "HIGH",
        "dependency_names": ["api-gateway"],
        "telemetry_sources": {
            "prometheus": None,
            "loki": 'service="frontend"',
            "tempo": None,
            "note": "No nginx Prometheus exporter or browser RUM deployed",
        },
    },
    {
        "name": "mysql-db",
        "service_type": "DATABASE",
        "port": 3307,
        "gateway_route": None,
        "is_internal_only": False,
        "criticality_tier": "CRITICAL",
        "dependency_names": [],
        "telemetry_sources": {
            "prometheus": None,
            "loki": 'service="mysql-db"',
            "tempo": "client_jdbc_spans_only",
            "note": "No mysqld_exporter deployed; DB pool metrics via HikariCP",
        },
    },
]

VERIFIED_GRAPH_EDGES: list[ServiceGraphEdge] = [
    ServiceGraphEdge(source="frontend", target="api-gateway", protocol="HTTP", auth_mode="JWT"),
    ServiceGraphEdge(source="api-gateway", target="auth-service", protocol="HTTP", auth_mode="NONE/JWT"),
    ServiceGraphEdge(source="api-gateway", target="catalog-service", protocol="HTTP", auth_mode="NONE/JWT"),
    ServiceGraphEdge(source="api-gateway", target="booking-service", protocol="HTTP", auth_mode="JWT"),
    ServiceGraphEdge(source="api-gateway", target="payment-service", protocol="HTTP", auth_mode="JWT"),
    ServiceGraphEdge(source="api-gateway", target="admin-service", protocol="HTTP", auth_mode="JWT_ADMIN"),
    ServiceGraphEdge(source="catalog-service", target="booking-service", protocol="HTTP", auth_mode="INTERNAL_API_KEY"),
    ServiceGraphEdge(source="booking-service", target="catalog-service", protocol="HTTP", auth_mode="NONE"),
    ServiceGraphEdge(source="booking-service", target="notification-service", protocol="HTTP", auth_mode="INTERNAL_API_KEY", is_optional=True),
    ServiceGraphEdge(source="payment-service", target="booking-service", protocol="HTTP", auth_mode="INTERNAL_API_KEY"),
    ServiceGraphEdge(source="admin-service", target="auth-service", protocol="HTTP", auth_mode="JWT_ADMIN"),
    ServiceGraphEdge(source="admin-service", target="catalog-service", protocol="HTTP", auth_mode="JWT_ADMIN"),
    ServiceGraphEdge(source="admin-service", target="booking-service", protocol="HTTP", auth_mode="JWT_ADMIN"),
    ServiceGraphEdge(source="auth-service", target="mysql-db", protocol="JDBC", auth_mode="DB_CREDS"),
    ServiceGraphEdge(source="catalog-service", target="mysql-db", protocol="JDBC", auth_mode="DB_CREDS"),
    ServiceGraphEdge(source="booking-service", target="mysql-db", protocol="JDBC", auth_mode="DB_CREDS"),
    ServiceGraphEdge(source="payment-service", target="mysql-db", protocol="JDBC", auth_mode="DB_CREDS"),
    ServiceGraphEdge(source="admin-service", target="mysql-db", protocol="JDBC", auth_mode="DB_CREDS"),
]


class ServiceRegistryService:
    """Manages repeatable synchronization and live status mapping for CineBook services."""

    def __init__(self, db: Session, prometheus: PrometheusAdapter | None = None) -> None:
        self.db = db
        self.repo = ServiceRepository(db)
        self.prometheus = prometheus

    def sync_registry(self, *, refresh_health: bool = True) -> dict[str, Any]:
        created_count = 0
        updated_count = 0
        for spec in VERIFIED_CINEBOOK_SERVICES:
            _, created = self.repo.upsert(**spec)
            if created:
                created_count += 1
            else:
                updated_count += 1

        health_source_available = False
        if refresh_health and self.prometheus is not None:
            try:
                statuses = self.prometheus.get_targets_health()
                health_source_available = True
                now_utc = utc_now_naive()
                for svc in self.repo.list_all():
                    if svc.telemetry_sources.get("prometheus") is None:
                        # Missing exporter MUST stay UNKNOWN — never mark DOWN as an app failure!
                        self.repo.update_health(svc, "UNKNOWN", None)
                    elif svc.name in statuses:
                        st = statuses[svc.name]
                        self.repo.update_health(svc, st, now_utc if st == "UP" else None)
                    else:
                        self.repo.update_health(svc, "UNKNOWN", None)
            except AdapterUnavailableError:
                health_source_available = False

        self.db.commit()
        return {
            "created": created_count,
            "updated": updated_count,
            "total": len(self.repo.list_all()),
            "health_source_available": health_source_available,
        }

    def list_services(self) -> list[Service]:
        return self.repo.list_all()

    def get_service_detail(self, service_id: int) -> ServiceDetailDto:
        svc = self.repo.get_by_id(service_id)
        if svc is None:
            raise AuraAppError("NOT_FOUND", f"Service {service_id} not found.", status_code=404)
        upstream = sorted({e.source for e in VERIFIED_GRAPH_EDGES if e.target == svc.name})
        downstream = sorted({e.target for e in VERIFIED_GRAPH_EDGES if e.source == svc.name})
        dto = ServiceDto.model_validate(svc)
        return ServiceDetailDto(**dto.model_dump(), upstream_services=upstream, downstream_services=downstream)

    def get_graph(self) -> ServiceGraphDto:
        nodes = [ServiceDto.model_validate(s) for s in self.repo.list_all()]
        return ServiceGraphDto(nodes=nodes, edges=VERIFIED_GRAPH_EDGES)

    def update_metadata(
        self,
        service_id: int,
        *,
        criticality_tier: str | None = None,
        is_internal_only: bool | None = None,
    ) -> Service:
        svc = self.repo.get_by_id(service_id)
        if svc is None:
            raise AuraAppError("NOT_FOUND", f"Service {service_id} not found.", status_code=404)
        updated = self.repo.update_metadata(
            svc,
            criticality_tier=criticality_tier,
            is_internal_only=is_internal_only,
        )
        self.db.commit()
        return updated
