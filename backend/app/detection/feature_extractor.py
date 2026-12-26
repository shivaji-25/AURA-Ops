from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..adapters import (
    ALLOWED_PROMETHEUS_SERVICES,
    AdapterQueryError,
    AdapterUnavailableError,
    PrometheusAdapter,
)
from .base import QualityStatus
from .data_quality import TimePoint, validate_series

# Verified Phase 3 Prometheus metric keys per service class
COMMON_FEATURES: tuple[str, ...] = (
    "process_cpu_usage",
    "jvm_heap_used_bytes",
    "jvm_threads_live",
    "http_request_rate",
    "http_error_rate",
    "http_latency_p95",
)
DB_FEATURES: tuple[str, ...] = (
    "hikaricp_connections_active",
    "hikaricp_connections_max",
)
DB_BACKED_SERVICES = frozenset(
    {"auth-service", "catalog-service", "booking-service", "payment-service", "admin-service"}
)


@dataclass
class ExtractedFeatureSeries:
    service_name: str
    feature_name: str
    unit: str
    status: QualityStatus
    points: list[TimePoint] = field(default_factory=list)
    latest_value: float | None = None
    latest_observed_at: datetime | None = None
    external_ref: str = ""
    dropped_invalid: int = 0
    dropped_duplicates: int = 0
    counter_resets: int = 0


def feature_names_for_service(service_name: str) -> list[str]:
    if service_name not in ALLOWED_PROMETHEUS_SERVICES:
        return []
    features = list(COMMON_FEATURES)
    if service_name in DB_BACKED_SERVICES:
        features.extend(DB_FEATURES)
    return features


def derive_ratio_series(
    numerator: ExtractedFeatureSeries,
    denominator: ExtractedFeatureSeries,
    *,
    service_name: str,
    feature_name: str,
    unit: str = "ratio",
) -> ExtractedFeatureSeries:
    """Align two UTC feature series and compute numerator/denominator safely (zero-div guarded)."""
    denom_map = {p.observed_at: p.value for p in denominator.points if p.value is not None}
    pts: list[TimePoint] = []
    for p in numerator.points:
        if p.value is None:
            continue
        d = denom_map.get(p.observed_at)
        if d is None or d <= 0.0:
            continue
        pts.append(TimePoint(observed_at=p.observed_at, value=p.value / d, quality=QualityStatus.VALID))

    if not pts:
        return ExtractedFeatureSeries(
            service_name=service_name,
            feature_name=feature_name,
            unit=unit,
            status=QualityStatus.INSUFFICIENT_DATA,
            external_ref=f"derived://{service_name}/{feature_name}",
        )
    return ExtractedFeatureSeries(
        service_name=service_name,
        feature_name=feature_name,
        unit=unit,
        status=QualityStatus.VALID,
        points=pts,
        latest_value=pts[-1].value,
        latest_observed_at=pts[-1].observed_at,
        external_ref=f"derived://{service_name}/{feature_name}",
    )


class FeatureExtractor:
    """Extracts aligned UTC feature series from Prometheus using Phase 4 verified templates."""

    def __init__(self, prometheus: PrometheusAdapter) -> None:
        self.prometheus = prometheus

    def extract_service_features(
        self,
        service_name: str,
        *,
        window_minutes: int = 30,
        step_sec: int = 15,
        now_utc: datetime | None = None,
        max_staleness_sec: float = 180.0,
    ) -> dict[str, ExtractedFeatureSeries]:
        now = now_utc or datetime.now(timezone.utc)
        start = now - timedelta(minutes=window_minutes)
        features = feature_names_for_service(service_name)
        extracted: dict[str, ExtractedFeatureSeries] = {}

        if not features:
            # frontend / mysql-db lack Prometheus exporters — explicit MISSING, never 0!
            extracted["exporter_availability"] = ExtractedFeatureSeries(
                service_name=service_name,
                feature_name="exporter_availability",
                unit="state",
                status=QualityStatus.MISSING,
                external_ref=f"prometheus://unavailable/{service_name}",
            )
            return extracted

        for key in features:
            try:
                signals = self.prometheus.query_range(
                    service_name,
                    key,
                    start_utc=start,
                    end_utc=now,
                    step_sec=step_sec,
                )
            except (AdapterUnavailableError, AdapterQueryError):
                extracted[key] = ExtractedFeatureSeries(
                    service_name=service_name,
                    feature_name=key,
                    unit="unknown",
                    status=QualityStatus.MISSING,
                    external_ref=f"prometheus://query_range?template={key}&service={service_name}",
                )
                continue

            raw_pairs = [(s.observed_at, float(s.metric_value) if s.metric_value is not None else None) for s in signals]
            unit = signals[0].unit if signals and signals[0].unit else "unknown"
            ext_ref = signals[0].external_ref if signals else f"prometheus://query_range?template={key}&service={service_name}"

            report = validate_series(
                raw_pairs,
                min_samples=1,
                now_utc=now,
                max_staleness_sec=None,  # keep historical points inside window
            )
            latest_val: float | None = None
            latest_ts: datetime | None = None
            status = report.status
            if report.valid_points:
                latest_val = report.valid_points[-1].value
                latest_ts = report.valid_points[-1].observed_at
                if (now - latest_ts).total_seconds() > max_staleness_sec:
                    status = QualityStatus.STALE

            extracted[key] = ExtractedFeatureSeries(
                service_name=service_name,
                feature_name=key,
                unit=unit,
                status=status,
                points=report.valid_points,
                latest_value=latest_val,
                latest_observed_at=latest_ts,
                external_ref=ext_ref,
                dropped_invalid=report.dropped_invalid,
                dropped_duplicates=report.dropped_duplicates,
                counter_resets=report.counter_resets,
            )

        # Derived features (safe zero-division handling)
        if "http_error_rate" in extracted and "http_request_rate" in extracted:
            extracted["http_error_ratio"] = derive_ratio_series(
                extracted["http_error_rate"],
                extracted["http_request_rate"],
                service_name=service_name,
                feature_name="http_error_ratio",
                unit="ratio",
            )
        if "hikaricp_connections_active" in extracted and "hikaricp_connections_max" in extracted:
            extracted["db_pool_utilization"] = derive_ratio_series(
                extracted["hikaricp_connections_active"],
                extracted["hikaricp_connections_max"],
                service_name=service_name,
                feature_name="db_pool_utilization",
                unit="ratio",
            )
        return extracted

    @staticmethod
    def build_feature_matrix(
        extracted: dict[str, ExtractedFeatureSeries],
        feature_order: list[str],
    ) -> tuple[list[datetime], list[list[float]]]:
        """Align selected features on shared UTC timestamps for Isolation Forest."""
        maps = {
            name: {p.observed_at: p.value for p in extracted[name].points if p.value is not None}
            for name in feature_order
            if name in extracted
        }
        if not feature_order or len(maps) != len(feature_order):
            return [], []
        common_ts = sorted(set.intersection(*(set(m.keys()) for m in maps.values())))
        matrix = [[float(maps[name][ts]) for name in feature_order] for ts in common_ts]
        return common_ts, matrix
