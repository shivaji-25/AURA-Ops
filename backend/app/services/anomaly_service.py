from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adapters import PrometheusAdapter
from ..core.errors import AuraAppError
from ..core.redaction import redact_text
from ..core.security import Principal
from ..database.base import utc_now_naive
from ..detection import (
    DetectionEngine,
    DetectionResult,
    FeatureExtractor,
    QualityStatus,
    compute_rolling_baseline,
    feature_names_for_service,
)
from ..models.anomaly import Anomaly
from ..models.evidence import EvidenceReference
from ..models.incident import Incident
from ..normalization import compute_payload_hash
from ..repositories.anomaly_repo import AnomalyRepository
from ..repositories.evidence_repo import EvidenceRepository
from ..repositories.incident_repo import IncidentRepository
from ..repositories.service_repo import ServiceRepository
from .audit_service import AuditService


class AnomalyService:
    """Orchestrates feature extraction, detection, deduplication, persistence, and auto-incidents."""

    def __init__(
        self,
        db: Session,
        *,
        prometheus: PrometheusAdapter,
        engine: DetectionEngine,
        cooldown_sec: int = 300,
    ) -> None:
        self.db = db
        self.prometheus = prometheus
        self.extractor = FeatureExtractor(prometheus)
        self.engine = engine
        self.cooldown_sec = cooldown_sec
        self.anomaly_repo = AnomalyRepository(db)
        self.incident_repo = IncidentRepository(db)
        self.evidence_repo = EvidenceRepository(db)
        self.service_repo = ServiceRepository(db)
        self.audit = AuditService(db)

    def _find_or_create_auto_incident(
        self,
        *,
        service_id: int,
        service_name: str,
        severity: str,
        reason: str,
        principal: Principal,
        now_utc: datetime,
    ) -> tuple[Incident, bool]:
        """Deduplicate auto-detected incidents per service within cooldown (never touch MANUAL_TEST)."""
        since = now_utc - timedelta(seconds=self.cooldown_sec)
        existing = self.db.scalar(
            select(Incident)
            .where(
                Incident.primary_service_id == service_id,
                Incident.source == "AUTO_DETECTED",
                Incident.status.in_(("OPEN", "INVESTIGATING")),
                Incident.updated_at >= since,
            )
            .order_by(Incident.updated_at.desc())
            .limit(1)
        )
        if existing is not None:
            existing.updated_at = now_utc
            self.db.flush()
            return existing, False

        inc = Incident(
            incident_key=f"AUTO-{uuid.uuid4().hex[:12].upper()}",
            title=redact_text(f"Auto-detected anomaly on {service_name}", 200),
            description=redact_text(reason, 2000),
            severity=severity,
            status="OPEN",
            source="AUTO_DETECTED",
            primary_service_id=service_id,
            correlation_window_key=f"{service_name}:{int(now_utc.timestamp() // max(self.cooldown_sec, 60))}",
            created_by=principal.subject,
        )
        created = self.incident_repo.create(inc)
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="INCIDENT_OPENED",
            entity_type="incident",
            entity_id=str(created.incident_id),
            incident_id=created.incident_id,
            metadata={"source": "AUTO_DETECTED", "service": service_name, "severity": severity},
        )
        return created, True

    def _persist_anomaly_result(
        self,
        *,
        service_id: int,
        incident_id: int | None,
        result: DetectionResult,
        principal: Principal,
        now_utc: datetime,
    ) -> tuple[Anomaly | None, bool]:
        dedup_material = f"{service_id}|{result.metric_or_feature_key}|{result.detector_type.value}"
        dedup_key = hashlib.sha256(dedup_material.encode("utf-8")).hexdigest()[:48]

        since = now_utc - timedelta(seconds=self.cooldown_sec)
        dup = self.anomaly_repo.find_recent_by_dedup_key(dedup_key, since_utc=since)
        if dup is not None:
            return dup, False

        # Attach compact redacted evidence reference
        ev_hash = compute_payload_hash(
            {
                "inc": incident_id,
                "svc": result.service_name,
                "metric": result.metric_or_feature_key,
                "det": result.detector_type.value,
                "val": result.observed_value,
                "bucket": int(now_utc.timestamp() // max(self.cooldown_sec, 60)),
            }
        )
        ev = self.evidence_repo.find_duplicate(incident_id=incident_id, payload_hash=ev_hash)
        if ev is None:
            ev = self.evidence_repo.create(
                EvidenceReference(
                    incident_id=incident_id,
                    service_id=service_id,
                    source_type="METRIC",
                    stance="SUPPORTING",
                    external_system="PROMETHEUS" if result.detector_type.value != "ISOLATION_FOREST" else "INTERNAL",
                    external_ref=result.external_ref,
                    payload_hash=ev_hash,
                    summary_redacted=redact_text(result.explanation, 1000),
                    metric_name=result.metric_or_feature_key,
                    metric_value=Decimal(str(round(result.observed_value, 6))) if result.observed_value is not None else None,
                    severity=result.severity.value,
                    data_quality_status=result.data_quality_status.value,
                    is_available=result.data_quality_status == QualityStatus.VALID,
                    observed_at=now_utc,
                )
            )

        anomaly = self.anomaly_repo.create(
            Anomaly(
                service_id=service_id,
                incident_id=incident_id,
                evidence_id=ev.evidence_id,
                signal_type="METRIC",
                metric_or_event_key=result.metric_or_feature_key,
                detector_name=result.detector_type.value,
                detector_version=result.detector_version,
                observed_value=Decimal(str(round(result.observed_value, 6))) if result.observed_value is not None else None,
                baseline_value=Decimal(str(round(result.expected_value, 6))) if result.expected_value is not None else None,
                expected_range=result.expected_range,
                anomaly_score=Decimal(str(round(result.raw_score, 4))) if result.raw_score is not None else None,
                configured_threshold=Decimal(str(round(result.threshold, 4))) if result.threshold is not None else None,
                severity=result.severity.value,
                observation_window=result.window_label,
                status="ACTIVE",
                data_quality_status=result.data_quality_status.value,
                explanation=redact_text(result.explanation, 2000),
                external_ref=result.external_ref,
                dedup_key=dedup_key,
                detected_at=now_utc,
            )
        )
        self.audit.record(
            actor_id=principal.subject,
            actor_role=principal.role.value,
            event_type="ANOMALY_DETECTED",
            entity_type="anomaly",
            entity_id=str(anomaly.anomaly_id),
            incident_id=incident_id,
            metadata={
                "service": result.service_name,
                "metric": result.metric_or_feature_key,
                "detector": result.detector_type.value,
                "severity": result.severity.value,
            },
        )
        return anomaly, True

    def run_detection(
        self,
        *,
        service_names: list[str] | None = None,
        window_minutes: int = 30,
        step_sec: int = 15,
        principal: Principal,
    ) -> dict[str, Any]:
        services = self.service_repo.list_all()
        if service_names is not None:
            wanted = set(service_names)
            services = [s for s in services if s.name in wanted]

        now_aware = datetime.now(timezone.utc)
        now_naive = utc_now_naive()
        total_checks = 0
        flagged_total = 0
        persisted_total = 0
        incidents_created = 0
        missing_checks = 0
        disagreements: list[dict[str, Any]] = []

        # Bounded parallel read-only feature extraction across services (DB writes stay single-threaded!)
        def _extract_one(svc_name: str):
            return svc_name, self.extractor.extract_service_features(
                svc_name, window_minutes=window_minutes, step_sec=step_sec, now_utc=now_aware
            )

        extracted_by_svc: dict[str, Any] = {}
        if len(services) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(services))) as pool:
                for svc_name, feat_map in pool.map(_extract_one, [s.name for s in services]):
                    extracted_by_svc[svc_name] = feat_map
        else:
            for s in services:
                _, extracted_by_svc[s.name] = _extract_one(s.name)

        for svc in services:
            extracted = extracted_by_svc[svc.name]
            report = self.engine.evaluate_service(
                svc.name,
                extracted,
                service_criticality=svc.criticality_tier,
                window_label=f"{window_minutes}m",
            )
            total_checks += len(report.results)
            missing_checks += sum(1 for r in report.results if r.data_quality_status != QualityStatus.VALID)

            if report.policy and report.policy.agreeing_detectors and report.policy.disagreeing_detectors:
                disagreements.append(
                    {
                        "service": svc.name,
                        "flagged_by": report.policy.agreeing_detectors,
                        "normal_by": report.policy.disagreeing_detectors,
                    }
                )

            flagged_results = [r for r in report.results if r.is_anomaly and r.data_quality_status == QualityStatus.VALID]
            if not flagged_results:
                continue

            flagged_total += len(flagged_results)
            incident_id: int | None = None
            if report.policy and report.policy.flagged:
                highest_sev = max(
                    (r.severity.value for r in flagged_results),
                    key=lambda s: {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}.get(s, 0),
                )
                inc, created = self._find_or_create_auto_incident(
                    service_id=svc.service_id,
                    service_name=svc.name,
                    severity=highest_sev,
                    reason=report.policy.reason,
                    principal=principal,
                    now_utc=now_naive,
                )
                incident_id = inc.incident_id
                if created:
                    incidents_created += 1

            for res in flagged_results:
                _, created = self._persist_anomaly_result(
                    service_id=svc.service_id,
                    incident_id=incident_id,
                    result=res,
                    principal=principal,
                    now_utc=now_naive,
                )
                if created:
                    persisted_total += 1

        self.db.commit()
        return {
            "evaluated_services": len(services),
            "total_checks": total_checks,
            "anomalies_flagged": flagged_total,
            "anomalies_persisted": persisted_total,
            "incidents_created": incidents_created,
            "unavailable_or_missing_checks": missing_checks,
            "disagreements": disagreements,
            "ran_at": now_aware,
        }

    def train_isolation_forest(
        self,
        *,
        service_names: list[str] | None = None,
        window_minutes: int = 60,
        step_sec: int = 15,
    ) -> dict[str, Any]:
        services = self.service_repo.list_all()
        if service_names is not None:
            wanted = set(service_names)
            services = [s for s in services if s.name in wanted]

        results: list[dict[str, Any]] = []
        now_aware = datetime.now(timezone.utc)
        for svc in services:
            features = feature_names_for_service(svc.name)
            if not features:
                results.append(
                    {"service_name": svc.name, "status": "MODEL_NOT_READY", "reason": "no Prometheus exporter"}
                )
                continue
            extracted = self.extractor.extract_service_features(
                svc.name, window_minutes=window_minutes, step_sec=step_sec, now_utc=now_aware
            )
            usable = [f for f in features if f in extracted and extracted[f].status == QualityStatus.VALID]
            ts_list, matrix = FeatureExtractor.build_feature_matrix(extracted, usable)
            state = self.engine.iforest.train(
                service_name=svc.name,
                feature_order=usable,
                timestamps=ts_list,
                matrix=matrix,
            )
            results.append(
                {
                    "service_name": svc.name,
                    "status": state.status,
                    "version": state.version,
                    "sample_count": state.sample_count,
                    "feature_order": state.feature_order,
                    "training_window_start": state.training_window_start.isoformat() if state.training_window_start else None,
                    "training_window_end": state.training_window_end.isoformat() if state.training_window_end else None,
                    "metadata": state.metadata,
                }
            )
        return {"trained_at": now_aware.isoformat(), "window_minutes": window_minutes, "results": results}

    def compute_baselines_snapshot(
        self,
        *,
        window_minutes: int = 15,
        step_sec: int = 15,
        service_name: str | None = None,
    ) -> list[dict[str, Any]]:
        services = self.service_repo.list_all()
        if service_name is not None:
            services = [s for s in services if s.name == service_name]
        out: list[dict[str, Any]] = []
        now_aware = datetime.now(timezone.utc)
        # Bounded parallel read-only feature extraction across services (DB writes stay single-threaded!)
        def _extract_one(svc_name: str):
            return svc_name, self.extractor.extract_service_features(
                svc_name, window_minutes=window_minutes, step_sec=step_sec, now_utc=now_aware
            )

        extracted_by_svc: dict[str, Any] = {}
        if len(services) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(services))) as pool:
                for svc_name, feat_map in pool.map(_extract_one, [s.name for s in services]):
                    extracted_by_svc[svc_name] = feat_map
        else:
            for s in services:
                _, extracted_by_svc[s.name] = _extract_one(s.name)

        for svc in services:
            extracted = extracted_by_svc[svc.name]
            for fname, series in sorted(extracted.items()):
                vals = [p.value for p in series.points if p.value is not None]
                b = compute_rolling_baseline(
                    service_name=svc.name,
                    metric_name=fname,
                    history_values=vals,
                    window_minutes=window_minutes,
                    min_samples=self.engine.zscore.min_samples,
                    window_start=series.points[0].observed_at if series.points else None,
                    window_end=series.points[-1].observed_at if series.points else None,
                )
                out.append(
                    {
                        "service_name": b.service_name,
                        "metric_name": b.metric_name,
                        "status": b.status.value,
                        "window_minutes": b.window_minutes,
                        "version": b.version,
                        "count": b.count,
                        "mean": b.mean,
                        "std": b.std,
                        "minimum": b.minimum,
                        "maximum": b.maximum,
                        "median": b.median,
                        "p95": b.p95,
                    }
                )
        return out

    def get_anomaly(self, anomaly_id: int) -> Anomaly:
        row = self.anomaly_repo.get_by_id(anomaly_id)
        if row is None:
            raise AuraAppError("NOT_FOUND", f"Anomaly {anomaly_id} not found.", status_code=404)
        return row

    def list_anomalies(self, **kwargs: Any) -> tuple[list[Anomaly], int]:
        return self.anomaly_repo.list_filtered(**kwargs)

    def get_summary(self) -> dict[str, Any]:
        return self.anomaly_repo.get_summary()
