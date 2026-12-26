from __future__ import annotations

from dataclasses import dataclass

from .probe_base import ProbeDefinition


@dataclass(frozen=True)
class CostModelConfig:
    version: str = "cost-v1.0"
    w_latency: float = 0.45
    w_requests: float = 0.25
    w_volume: float = 0.20
    w_impact: float = 0.10
    ref_latency_ms: float = 2000.0
    ref_requests: float = 5.0
    ref_volume_kb: float = 64.0


class DiagnosticCostEstimator:
    """Explainable normalized diagnostic cost model (strictly positive costs)."""

    def __init__(self, config: CostModelConfig | None = None) -> None:
        self.config = config or CostModelConfig()

    @property
    def version(self) -> str:
        return self.config.version

    def estimate_cost(self, probe: ProbeDefinition) -> float:
        if probe.estimated_cost <= 0.0:
            raise ValueError(f"Probe '{probe.probe_code}' estimated_cost must be > 0.")
        return round(float(probe.estimated_cost), 4)

    def measure_actual_cost(
        self,
        *,
        latency_ms: float,
        request_count: int = 1,
        volume_bytes: int = 0,
        service_impact_score: float = 0.1,
    ) -> float:
        if latency_ms < 0 or request_count < 0 or volume_bytes < 0 or service_impact_score < 0:
            raise ValueError("Cost inputs must be non-negative.")
        c = self.config
        norm_lat = latency_ms / c.ref_latency_ms
        norm_req = request_count / c.ref_requests
        norm_vol = (volume_bytes / 1024.0) / c.ref_volume_kb
        raw = c.w_latency * norm_lat + c.w_requests * norm_req + c.w_volume * norm_vol + c.w_impact * service_impact_score
        return round(max(0.05, raw), 4)
