# Service Health Architecture

- **Database (`aura_ops.services`):** Stores 9 registered CineBook components (`service_id`, `name`, `service_type`, `port`, `gateway_route`, `is_internal_only`, `criticality_tier`, `dependency_names`, `telemetry_sources`, `health_status`, `last_seen_at`, `created_at`).
- **Prometheus Grouped Queries (`GROUPED_METRIC_TEMPLATES`):** `process_cpu_usage`, `jvm_heap_used_bytes`, `jvm_heap_max_bytes`, `http_request_rate`, `http_error_rate`, `http_latency_p95`, `hikaricp_connections_active`, `hikaricp_connections_max`.
- **Exporters Gap:** `mysql-exporter` and `nginx-exporter` are commented out in `observability/prometheus/prometheus.yml`; therefore `frontend` (`80`) and `mysql-db` (`3307`) remain `UNKNOWN` honestly.
- **Loki & Tempo:** Loaded on demand in `GET /api/v1/services/{service_id}/details` (`query_logs` redacted, `query_traces` from Tempo).
