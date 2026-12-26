# Module 01: System Overview Verification Report

## Environment & Observability Verification
- **Docker Containers:** `15 / 15` running (`7` CineBook Spring Boot services, `cinebook-frontend`, `cinebook-mysql` healthy, `aura-prometheus`, `aura-grafana`, `aura-loki`, `aura-alloy`, `aura-tempo`, `aura-otel-collector`).
- **Endpoints Verified:**
  - `http://localhost:5173` -> HTTP `200`
  - `http://127.0.0.1:8000/health` -> HTTP `200` (`mysql: ok, prometheus: ok, loki: ok, tempo: ok`)
  - `http://127.0.0.1:9090/api/v1/targets` -> HTTP `200`
  - `http://127.0.0.1:3000/api/health` -> HTTP `200` (`Grafana 11.2.2`, provisioned dashboard `uid=cinebook-app-obs`, `8` panels)
  - `http://127.0.0.1:3100/ready` -> HTTP `200` (`ready`)
  - `http://127.0.0.1:3200/ready` -> HTTP `200` (`ready`)
  - `http://localhost:80` -> HTTP `200` (`CineBook`)

## Automated Test Results
- **Module 01 Backend Tests (`tests/unit/test_module01_system_overview.py`):** **`2 passed, 0 failed, 0 skipped`** in `16.57s`
- **Frontend Vitest (`npm test -- --run`):** **`5 passed (5)`** in `15.78s`
- **Frontend Production Build (`npm run build`):** **`2,874 modules`** built in `9.17s` (exit `0`)
- **Security Hygiene (`scripts/security_hygiene_check.py`):** **`SECURITY_HYGIENE_OK`** (`292` tracked files, `0` secret matches)
