from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from ..adapters import PrometheusAdapter
from ..detection import FeatureExtractor, QualityStatus, compute_rolling_baseline


@dataclass(frozen=True)
class MetricEvidenceItem:
    service_name: str
    metric_name: str
    signal_category: str  # e.g., CPU_SATURATION, MEMORY_PRESSURE, LATENCY_ELEVATION, ...
    observed_value: float | None
    baseline_mean: float | None
    unit: str
    status: QualityStatus
    is_elevated: bool
    rule_id: str
    explanation: str
    external_ref: str
    observed_at: datetime | None


METRIC_RULES: dict[str, tuple[str, float, str]] = {
    "process_cpu_usage": ("CPU_SATURATION", 0.70, "METRIC_RULE_CPU"),
    "http_latency_p95": ("LATENCY_ELEVATION", 1.00, "METRIC_RULE_LATENCY"),
    "http_error_ratio": ("ERROR_RATE_ELEVATION", 0.05, "METRIC_RULE_ERROR_RATIO"),
    "db_pool_utilization": ("DB_POOL_SATURATION", 0.75, "METRIC_RULE_DB_POOL"),
    "jvm_threads_live": ("THREAD_PRESSURE", 160.0, "METRIC_RULE_THREADS"),
    "http_request_rate": ("ABNORMAL_TRAFFIC", 5.0, "METRIC_RULE_TRAFFIC"),
}


class MetricEvidenceAnalyzer:
    """Analyzes verified Prometheus metrics within the incident window."""

    def __init__(self, prometheus: PrometheusAdapter) -> None:
        self.extractor = FeatureExtractor(prometheus)

    def analyze_services(
        self,
        services: list[str],
        *,
        window_minutes: int = 30,
        step_sec: int = 15,
        now_utc: datetime | None = None,
    ) -> list[MetricEvidenceItem]:
        def _extract(svc: str):
            return svc, self.extractor.extract_service_features(
                svc, window_minutes=window_minutes, step_sec=step_sec, now_utc=now_utc
            )

        extracted_map: dict[str, dict] = {}
        if len(services) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(services))) as pool:
                for svc, data in pool.map(_extract, services):
                    extracted_map[svc] = data
        else:
            for svc in services:
                _, extracted_map[svc] = _extract(svc)

        items: list[MetricEvidenceItem] = []
        for svc in sorted(extracted_map.keys()):
            feats = extracted_map[svc]
            for metric_name, series in sorted(feats.items()):
                if metric_name not in METRIC_RULES:
                    if metric_name == "jvm_heap_used_bytes":
                        vals = [p.value for p in series.points if p.value is not None]
                        b = compute_rolling_baseline(
                            service_name=svc,
                            metric_name=metric_name,
                            history_values=vals[:-1] if len(vals) > 1 else [],
                            min_samples=5,
                        )
                        is_high = bool(
                            series.status == QualityStatus.VALID
                            and series.latest_value is not None
                            and series.latest_value >= 280_000_000.0
                        )
                        items.append(
                            MetricEvidenceItem(
                                service_name=svc,
                                metric_name=metric_name,
                                signal_category="MEMORY_PRESSURE",
                                observed_value=series.latest_value,
                                baseline_mean=b.mean,
                                unit=series.unit,
                                status=series.status,
                                is_elevated=is_high,
                                rule_id="METRIC_RULE_HEAP",
                                explanation=(
                                    f"{svc} jvm_heap_used_bytes={series.latest_value} (status={series.status.value})"
                                    if series.status == QualityStatus.VALID
                                    else f"{svc} jvm_heap_used_bytes unavailable ({series.status.value})"
                                ),
                                external_ref=series.external_ref,
                                observed_at=series.latest_observed_at,
                            )
                        )
                    continue

                category, threshold, rule_id = METRIC_RULES[metric_name]
                if series.status != QualityStatus.VALID or series.latest_value is None:
                    items.append(
                        MetricEvidenceItem(
                            service_name=svc,
                            metric_name=metric_name,
                            signal_category=category,
                            observed_value=None,
                            baseline_mean=None,
                            unit=series.unit,
                            status=series.status,
                            is_elevated=False,
                            rule_id=rule_id,
                            explanation=f"{svc} {metric_name} unavailable ({series.status.value}); NOT treated as normal.",
                            external_ref=series.external_ref,
                            observed_at=series.latest_observed_at,
                        )
                    )
                    continue

                vals = [p.value for p in series.points if p.value is not None]
                b = compute_rolling_baseline(
                    service_name=svc,
                    metric_name=metric_name,
                    history_values=vals[:-1] if len(vals) > 1 else [],
                    min_samples=5,
                )
                elevated = series.latest_value >= threshold
                items.append(
                    MetricEvidenceItem(
                        service_name=svc,
                        metric_name=metric_name,
                        signal_category=category,
                        observed_value=series.latest_value,
                        baseline_mean=b.mean,
                        unit=series.unit,
                        status=series.status,
                        is_elevated=elevated,
                        rule_id=rule_id,
                        explanation=(
                            f"{svc} {metric_name}={series.latest_value:.4g} {series.unit} "
                            f"{'>=' if elevated else '<'} {threshold:.4g} (baseline_mean={f'{b.mean:.4g}' if b.mean is not None else 'n/a'})"
                        ),
                        external_ref=series.external_ref,
                        observed_at=series.latest_observed_at,
                    )
                )
        return items
