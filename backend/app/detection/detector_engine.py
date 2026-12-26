from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .base import DetectionResult
from .feature_extractor import ExtractedFeatureSeries, FeatureExtractor
from .isolation_forest import IsolationForestDetector
from .severity import PolicyDecision, evaluate_combined_policy
from .threshold_detector import StaticThresholdDetector
from .zscore_detector import RollingZScoreDetector


@dataclass
class ServiceDetectionReport:
    service_name: str
    results: list[DetectionResult] = field(default_factory=list)
    policy: PolicyDecision | None = None


class DetectionEngine:
    """Orchestrates Threshold, Rolling Z-Score, and Isolation Forest detectors independently.

    Preserves every individual detector output and disagreement for research transparency.
    """

    def __init__(
        self,
        *,
        threshold_detector: StaticThresholdDetector | None = None,
        zscore_detector: RollingZScoreDetector | None = None,
        iforest_detector: IsolationForestDetector | None = None,
        min_agreeing_detectors: int = 1,
    ) -> None:
        self.threshold = threshold_detector or StaticThresholdDetector()
        self.zscore = zscore_detector or RollingZScoreDetector()
        self.iforest = iforest_detector or IsolationForestDetector()
        self.min_agreeing_detectors = min_agreeing_detectors

    def evaluate_service(
        self,
        service_name: str,
        extracted: dict[str, ExtractedFeatureSeries],
        *,
        service_criticality: str = "MEDIUM",
        window_label: str = "30m",
    ) -> ServiceDetectionReport:
        results: list[DetectionResult] = []

        for key in sorted(extracted.keys()):
            series = extracted[key]
            t_res = self.threshold.detect(series, service_criticality=service_criticality, window_label=window_label)
            if t_res is not None:
                results.append(t_res)

            if key != "exporter_availability":
                z_res = self.zscore.detect(series, service_criticality=service_criticality)
                results.append(z_res)

        # Multivariate Isolation Forest inference (if model trained for this service)
        model_state = self.iforest._models.get(service_name)
        if model_state is not None and model_state.status == "READY":
            ts_list, matrix = FeatureExtractor.build_feature_matrix(extracted, model_state.feature_order)
            latest_vec = matrix[-1] if matrix else None
            if_res = self.iforest.detect(
                service_name=service_name,
                feature_vector=latest_vec,
                feature_order=model_state.feature_order,
                service_criticality=service_criticality,
                window_label=window_label,
            )
            results.append(if_res)
        else:
            results.append(
                self.iforest.detect(
                    service_name=service_name,
                    feature_vector=None,
                    feature_order=[],
                    service_criticality=service_criticality,
                    window_label=window_label,
                )
            )

        policy = evaluate_combined_policy(results, min_agreeing_detectors=self.min_agreeing_detectors)
        return ServiceDetectionReport(service_name=service_name, results=results, policy=policy)

    def metadata(self) -> dict[str, Any]:
        return {
            "detectors": [self.threshold.metadata(), self.zscore.metadata(), self.iforest.metadata()],
            "min_agreeing_detectors": self.min_agreeing_detectors,
        }
