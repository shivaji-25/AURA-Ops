# Service Health Data Mapping Matrix (`SERVICE_HEALTH_DATA_MAPPING.md`)

> **Last Verified:** 2026-12-26

| Service | Type | Port / Exposure | Health Source | Prometheus | Grafana | Loki | Tempo | Notes |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `api-gateway` | `GATEWAY` | `8080` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="api-gateway"` | Yes | Entry point |
| `auth-service` | `MICROSERVICE` | `8081` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="auth-service"` | Yes | JWT issuer |
| `catalog-service` | `MICROSERVICE` | `8082` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="catalog-service"` | Yes | Cycle ↔ `booking-service` |
| `booking-service` | `MICROSERVICE` | `8083` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="booking-service"` | Yes | HikariCP pool |
| `payment-service` | `MICROSERVICE` | `8084` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="payment-service"` | Yes | Optional |
| `notification-service` | `MICROSERVICE` | `8085` **internal-only** (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="notification-service"` | Yes | Never host-exposed |
| `admin-service` | `MICROSERVICE` | `8086` host (`9091` internal) | `prometheus_target` | `mycinebook-services` (`3s`) | `cinebook-app-obs` | `service="admin-service"` | Yes | Admin APIs |
| `frontend` | `FRONTEND` | `80` host | `http_probe` (live) / `UNKNOWN` (summary) | No exporter | — | `service="frontend"` | None | Optional `nginx-exporter` profile inactive |
| `mysql-db` | `DATABASE` | `3307→3306` | `mysql_ping` (live) / `UNKNOWN` (summary) | No exporter | — | `service="mysql-db"` | Client JDBC spans | Optional `mysqld-exporter` profile inactive |
