from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized AURA-Ops backend configuration loaded from environment / .env."""

    app_name: str = "AURA-Ops Backend"
    app_env: Literal["development", "testing", "production"] = "development"
    app_version: str = "0.4.0"
    api_v1_prefix: str = "/api/v1"

    # Network & CORS (loopback-only by default for local development)
    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (separate aura_ops schema; never CineBook business DBs)
    database_url: str = Field(
        default="mysql+pymysql://aura_ops_app:change_me@127.0.0.1:3307/aura_ops?charset=utf8mb4",
        description="SQLAlchemy connection URL for the isolated aura_ops schema",
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_recycle_sec: int = Field(default=1800, ge=60)
    db_pool_timeout_sec: int = Field(default=10, ge=1, le=60)
    db_echo: bool = False

    # Observability backends (Phase 3 verified loopback endpoints)
    prometheus_url: str = "http://127.0.0.1:9090"
    loki_url: str = "http://127.0.0.1:3100"
    tempo_url: str = "http://127.0.0.1:3200"
    grafana_url: str = "http://127.0.0.1:3000"
    telemetry_timeout_sec: float = Field(default=5.0, ge=0.5, le=30.0)
    telemetry_max_retries: int = Field(default=1, ge=0, le=3)
    telemetry_max_log_limit: int = Field(default=100, ge=1, le=500)
    telemetry_max_trace_limit: int = Field(default=20, ge=1, le=100)

    # Security / JWT (isolated identity domain from MyCineBook)
    aura_jwt_secret: str = Field(
        default="",
        description="HS256 signing secret (>=32 chars); must be provided in env / .env",
    )
    aura_jwt_issuer: str = "aura-ops"
    aura_jwt_audience: str = "aura-ops-api"
    aura_jwt_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    auth_required: bool = True

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Phase 5 — Anomaly Detection Settings
    detection_enabled: bool = False  # Disabled by default in tests; enable via env for periodic background sweeps
    detection_interval_sec: int = Field(default=60, ge=15, le=3600)
    detection_window_minutes: int = Field(default=30, ge=5, le=120)
    detection_baseline_window_minutes: int = Field(default=15, ge=5, le=60)
    detection_z_threshold: float = Field(default=3.0, gt=0.0, le=10.0)
    detection_min_baseline_samples: int = Field(default=8, ge=3, le=200)
    detection_iforest_min_samples: int = Field(default=20, ge=10, le=1000)
    detection_iforest_contamination: float = Field(default=0.05, gt=0.0, le=0.5)
    detection_iforest_random_state: int = 42
    detection_cooldown_sec: int = Field(default=300, ge=30, le=3600)
    detection_min_agreeing_detectors: int = Field(default=1, ge=1, le=3)

    # Phase 12C — Behavioral Invariant Scheduler Settings
    invariant_scheduler_enabled: bool = False  # Disabled by default to stay laptop-friendly
    invariant_scheduler_interval_sec: int = Field(default=300, ge=30, le=3600)
    invariant_scheduler_timeout_sec: float = Field(default=30.0, ge=5.0, le=120.0)
    invariant_cooldown_sec: int = Field(default=300, ge=30, le=3600)
    invariant_gateway_url: str = "http://localhost:8080"

    # Phase 12C-06 — Read-Only Behavioral Evidence DB Views (aura_ops_ro)
    aura_ro_evidence_enabled: bool = False
    aura_ro_db_host: str = "127.0.0.1"
    aura_ro_db_port: int = Field(default=3307, ge=1, le=65535)
    aura_ro_db_username: str = "aura_ops_ro"
    aura_ro_db_password: str = ""
    aura_ro_db_name: str = "aura_ops_ro_views"
    aura_ro_query_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)

    # Real-Time Service Health Monitor Settings
    health_monitor_enabled: bool = True
    health_check_interval_seconds: float = Field(default=3.0, ge=1.0, le=60.0)
    health_check_timeout_seconds: float = Field(default=2.0, ge=0.5, le=15.0)
    health_failure_threshold: int = Field(default=2, ge=1, le=10)
    health_recovery_threshold: int = Field(default=2, ge=1, le=10)
    health_max_concurrency: int = Field(default=4, ge=1, le=16)
    health_stale_after_seconds: float = Field(default=15.0, ge=5.0, le=300.0)
    health_dependency_check_interval_seconds: float = Field(default=9.0, ge=3.0, le=120.0)
    health_mysql_probe_enabled: bool = True
    health_frontend_probe_enabled: bool = True
    health_frontend_url: str = "http://localhost:80/"
    health_alloy_url: str = "http://127.0.0.1:12345"
    health_otel_collector_url: str = ""  # Internal-only by default (4317/4318 not published)
    health_incident_cooldown_seconds: int = Field(default=60, ge=10, le=3600)
    health_native_probe_fallback: bool = True  # No-Docker mode: direct TCP/HTTP probes when Prometheus is unreachable
    health_native_probe_host: str = "127.0.0.1"
    health_auto_orchestrate_on_down: bool = True  # Auto-run RCA -> Diagnostics -> Recommend -> Audit when a service drops

    # Phase 13 — Notification Engine & Low-Risk Automation Controls (SIMULATION_ONLY)
    notification_email_mode: Literal["disabled", "local_test"] = "disabled"
    notification_max_retries: int = Field(default=3, ge=1, le=5)
    notification_escalation_minutes: int = Field(default=15, ge=1, le=240)
    auto_low_risk_simulation_enabled: bool = False
    standing_approved_low_risk_actions: str = "COLLECT_ADDITIONAL_EVIDENCE,RECOMMEND_MANUAL_INVESTIGATION,SIMULATE_RESOURCE_ADJUSTMENT"

    model_config = SettingsConfigDict(
        env_file=("backend/.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("prometheus_url", "loki_url", "tempo_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_security(self) -> None:
        if self.auth_required and len(self.aura_jwt_secret) < 32:
            raise ValueError("AURA_JWT_SECRET must be at least 32 characters when AUTH_REQUIRED=true.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
