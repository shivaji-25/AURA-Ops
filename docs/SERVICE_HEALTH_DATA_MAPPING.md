# Service Health Data Accuracy Matrix

| Service | Port | Type | Exporter | DB Status | Live Health Status | Freshness |
|---|---|---|---|---|---|---|
| `api-gateway` | `8080` | `GATEWAY` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `auth-service` | `8081` | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `catalog-service` | `8082` | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `booking-service` | `8083` | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `payment-service` | `8084` | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `notification-service` | `8085` (internal) | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `admin-service` | `8086` | `MICROSERVICE` | `mycinebook-services` | `UP` | `UP` | `FRESH` |
| `frontend` | `80` | `FRONTEND` | None (`nginx-exporter` disabled) | `UNKNOWN` | `UNKNOWN` | `MISSING` |
| `mysql-db` | `3307` | `DATABASE` | None (`mysql-exporter` disabled) | `UNKNOWN` | `UNKNOWN` | `MISSING` |
