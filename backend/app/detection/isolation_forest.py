from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from .base import BaseDetector, DetectionResult, DetectorType, QualityStatus, SeverityLevel
from .severity import classify_severity


@dataclass
class IsolationForestModelState:
    service_name: str
    feature_order: list[str]
    version: str
    status: str  # "READY" | "MODEL_NOT_READY" (API-compatible)
    readiness_stage: str = "MODEL_NOT_READY"  # "MODEL_NOT_READY" | "TRAINED" | "EVALUATED"
    sample_count: int = 0
    temporal_coverage_minutes: float = 0.0
    trained_at: datetime | None = None
    training_window_start: datetime | None = None
    training_window_end: datetime | None = None
    random_state: int = 42
    n_estimators: int = 100
    contamination: float = 0.05
    score_threshold: float = 0.0
    scaler: StandardScaler | None = None
    model: IsolationForest | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class IsolationForestDetector(BaseDetector):
    """In-memory, deterministic Scikit-learn Isolation Forest per service.

    Never deserializes untrusted pickle files; models are trained exclusively from validated
    local telemetry windows and held in trusted process memory with explicit versioning.
    NOTE: contamination is an operational hyperparameter, NOT a production anomaly rate.
    """

    detector_type = DetectorType.ISOLATION_FOREST
    version = "iforest-v1.0"

    def __init__(
        self,
        *,
        min_training_samples: int = 20,
        n_estimators: int = 100,
        contamination: float = 0.05,
        random_state: int = 42,
    ) -> None:
        self.min_training_samples = min_training_samples
        self.n_estimators = n_estimators
        self.contamination = contamination
        self.random_state = random_state
        self._models: dict[str, IsolationForestModelState] = {}
        self.validate_config()

    def validate_config(self) -> None:
        if self.min_training_samples < 10:
            raise ValueError("min_training_samples must be >= 10")
        if not (0.0 < self.contamination <= 0.5):
            raise ValueError("contamination must be in (0, 0.5]")
        if self.n_estimators < 10:
            raise ValueError("n_estimators must be >= 10")

    def is_ready(self, service_name: str | None = None) -> tuple[bool, str]:
        if service_name is not None:
            st = self._models.get(service_name)
            if st is None or st.status != "READY":
                return False, "MODEL_NOT_READY"
            return True, "ok"
        ready_count = sum(1 for m in self._models.values() if m.status == "READY")
        return (ready_count > 0, f"{ready_count} service model(s) ready" if ready_count else "MODEL_NOT_READY")

    def metadata(self) -> dict[str, Any]:
        return {
            "detector_type": self.detector_type.value,
            "version": self.version,
            "min_training_samples": self.min_training_samples,
            "n_estimators": self.n_estimators,
            "contamination": self.contamination,
            "random_state": self.random_state,
            "models": [
                {
                    "service_name": m.service_name,
                    "status": m.status,
                    "readiness_stage": m.readiness_stage,
                    "version": m.version,
                    "feature_order": m.feature_order,
                    "sample_count": m.sample_count,
                    "temporal_coverage_minutes": round(m.temporal_coverage_minutes, 2),
                    "workload_coverage": "LOW_SAMPLE_WARNING" if (0 < m.sample_count < 60) else ("ADEQUATE" if m.sample_count >= 60 else "NONE"),
                    "trained_at": m.trained_at.isoformat() if m.trained_at else None,
                    "training_window_start": m.training_window_start.isoformat() if m.training_window_start else None,
                    "training_window_end": m.training_window_end.isoformat() if m.training_window_end else None,
                }
                for m in sorted(self._models.values(), key=lambda x: x.service_name)
            ],
        }

    def list_models(self) -> list[dict[str, Any]]:
        return self.metadata()["models"]

    def train(
        self,
        *,
        service_name: str,
        feature_order: list[str],
        timestamps: list[datetime],
        matrix: list[list[float]],
    ) -> IsolationForestModelState:
        if len(matrix) < self.min_training_samples or not feature_order:
            state = IsolationForestModelState(
                service_name=service_name,
                feature_order=list(feature_order),
                version=self.version,
                status="MODEL_NOT_READY",
                sample_count=len(matrix),
                random_state=self.random_state,
                n_estimators=self.n_estimators,
                contamination=self.contamination,
                metadata={"reason": f"need >= {self.min_training_samples} aligned samples, got {len(matrix)}"},
            )
            self._models[service_name] = state
            return state

        X = np.asarray(matrix, dtype=np.float64)
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        model = IsolationForest(
            n_estimators=self.n_estimators,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=1,  # deterministic & resource-conscious on local laptop
        )
        model.fit(X_scaled)
        version_tag = f"{self.version}-{service_name}-n{len(matrix)}"
        coverage_min = (
            (timestamps[-1] - timestamps[0]).total_seconds() / 60.0
            if len(timestamps) >= 2
            else 0.0
        )
        state = IsolationForestModelState(
            service_name=service_name,
            feature_order=list(feature_order),
            version=version_tag,
            status="READY",
            readiness_stage="TRAINED",  # Never EVALUATED without ground-truth fault labels!
            sample_count=len(matrix),
            temporal_coverage_minutes=round(coverage_min, 2),
            trained_at=datetime.now(timezone.utc),
            training_window_start=timestamps[0] if timestamps else None,
            training_window_end=timestamps[-1] if timestamps else None,
            random_state=self.random_state,
            n_estimators=self.n_estimators,
            contamination=self.contamination,
            score_threshold=0.0,
            scaler=scaler,
            model=model,
            metadata={"workload_coverage": "LOW_SAMPLE_WARNING" if len(matrix) < 60 else "ADEQUATE"},
        )
        self._models[service_name] = state
        return state

    def detect(
        self,
        *,
        service_name: str,
        feature_vector: list[float] | None,
        feature_order: list[str],
        service_criticality: str = "MEDIUM",
        window_label: str = "30m",
    ) -> DetectionResult:
        state = self._models.get(service_name)
        if state is None or state.status != "READY" or state.model is None or state.scaler is None:
            return DetectionResult(
                service_name=service_name,
                metric_or_feature_key="multivariate_features",
                detector_type=self.detector_type,
                detector_version=self.version,
                is_anomaly=False,
                data_quality_status=QualityStatus.INSUFFICIENT_DATA,
                observed_value=None,
                expected_value=None,
                expected_range="decision_function >= 0.0",
                raw_score=None,
                threshold=0.0,
                severity=SeverityLevel.LOW,
                explanation="MODEL_NOT_READY: insufficient representative telemetry for Isolation Forest training.",
                window_label=window_label,
                metadata={"model_status": "MODEL_NOT_READY"},
            )

        if feature_vector is None or feature_order != state.feature_order or len(feature_vector) != len(state.feature_order):
            return DetectionResult(
                service_name=service_name,
                metric_or_feature_key=",".join(state.feature_order),
                detector_type=self.detector_type,
                detector_version=state.version,
                is_anomaly=False,
                data_quality_status=QualityStatus.MISSING,
                observed_value=None,
                expected_value=None,
                expected_range="decision_function >= 0.0",
                raw_score=None,
                threshold=0.0,
                severity=SeverityLevel.LOW,
                explanation="Missing or misaligned feature vector for Isolation Forest inference.",
                window_label=window_label,
            )

        X_scaled = state.scaler.transform(np.asarray([feature_vector], dtype=np.float64))
        decision_score = float(state.model.decision_function(X_scaled)[0])
        pred = int(state.model.predict(X_scaled)[0])
        is_anomaly = pred == -1

        if is_anomaly:
            sev, reasons = classify_severity(
                metric_name="multivariate_iforest",
                observed_value=None,
                service_criticality=service_criticality,
            )
            explanation = (
                f"Isolation Forest flagged multivariate outlier (decision_function={decision_score:.4f} < 0.0, "
                f"features={len(state.feature_order)}, train_n={state.sample_count}); " + "; ".join(reasons)
            )
        else:
            sev = SeverityLevel.LOW
            explanation = (
                f"Isolation Forest score={decision_score:.4f} >= 0.0 (normal within {state.sample_count}-sample model)."
            )

        return DetectionResult(
            service_name=service_name,
            metric_or_feature_key="multivariate_features",
            detector_type=self.detector_type,
            detector_version=state.version,
            is_anomaly=is_anomaly,
            data_quality_status=QualityStatus.VALID,
            observed_value=round(decision_score, 4),
            expected_value=0.0,
            expected_range=">= 0.0 (inlier)",
            raw_score=round(decision_score, 4),
            threshold=0.0,
            severity=sev,
            explanation=explanation,
            window_label=window_label,
            external_ref=f"iforest://{service_name}/{state.version}",
            metadata={"feature_order": state.feature_order, "train_samples": state.sample_count},
        )
