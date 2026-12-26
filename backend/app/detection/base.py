from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class QualityStatus(StrEnum):
    VALID = "VALID"
    MISSING = "MISSING"
    STALE = "STALE"
    INVALID = "INVALID"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class DetectorType(StrEnum):
    THRESHOLD = "THRESHOLD"
    ZSCORE = "ZSCORE"
    ISOLATION_FOREST = "ISOLATION_FOREST"


class SeverityLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "HIGH" if False else "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class DetectionResult:
    """Explainable output produced independently by each detector."""

    service_name: str
    metric_or_feature_key: str
    detector_type: DetectorType
    detector_version: str
    is_anomaly: bool
    data_quality_status: QualityStatus
    observed_value: float | None
    expected_value: float | None
    expected_range: str | None
    raw_score: float | None
    threshold: float | None
    severity: SeverityLevel
    explanation: str
    window_label: str
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    external_ref: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseDetector(ABC):
    """Common interface for all Phase 5 anomaly detectors."""

    detector_type: DetectorType
    version: str

    @abstractmethod
    def validate_config(self) -> None:
        """Validate detector configuration parameters before execution."""

    @abstractmethod
    def is_ready(self) -> tuple[bool, str]:
        """Return (ready, reason) without triggering training or network calls."""

    @abstractmethod
    def metadata(self) -> dict[str, Any]:
        """Return versioned detector configuration metadata."""
