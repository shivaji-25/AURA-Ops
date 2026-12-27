from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from ..adapters import PrometheusAdapter
from ..core.redaction import redact_text
from .base import BehavioralInvariantDef, BusinessObservation, EvidenceAvailability
from .db_evidence_adapter import ReadOnlyEvidenceDbAdapter


class BusinessEvidenceCollector:
    """Strictly read-only business evidence collector.

    IMPORTANT SECURITY INVARIANT:
    - Zero direct SQL access to MyCineBook schemas (`aura_ops_app` remains isolated).
    - Never creates bookings, payments, refunds, or mutations.
    - Uses ONLY approved read-only views (`aura_ops_ro_views.*` via `aura_ops_ro`)
      when explicitly enabled; otherwise returns empty observations yielding
      INSUFFICIENT_EVIDENCE.
    """

    def __init__(
        self,
        *,
        gateway_base_url: str = "http://localhost:8080",
        prometheus: PrometheusAdapter | None = None,
        db_evidence: ReadOnlyEvidenceDbAdapter | None = None,
        timeout_sec: float = 5.0,
    ) -> None:
        self.gateway_base_url = gateway_base_url.rstrip("/")
        self.prometheus = prometheus
        self.db_evidence = db_evidence
        self.timeout_sec = timeout_sec

    def _infra_status(self, service_name: str) -> str:
        if self.prometheus is None:
            return "UNKNOWN"
        try:
            res = self.prometheus.query_instant(service_name, "service_up")
            if getattr(res, "data_quality_status", None) != "VALID" or res.metric_value is None:
                return "UNKNOWN"
            return "NORMAL" if float(res.metric_value) == 1.0 else "DEGRADED"
        except Exception:
            return "UNKNOWN"

    def collect(self, invariant: BehavioralInvariantDef) -> BusinessObservation:
        now = datetime.now(timezone.utc)
        infra = self._infra_status(invariant.primary_service)

        if invariant.availability == EvidenceAvailability.REQUIRES_RO_DB_APPROVAL:
            if self.db_evidence is not None and self.db_evidence.is_enabled:
                data, ext_ref, _ = self.db_evidence.collect_observation_data(invariant.invariant_code)
                return BusinessObservation(
                    invariant_code=invariant.invariant_code,
                    service_name=invariant.primary_service,
                    workflow=invariant.workflow,
                    workflow_ref=invariant.invariant_code.lower(),
                    observed_at=now,
                    data=data,
                    source_type="RO_DB_VIEW",
                    external_ref=redact_text(ext_ref),
                    http_status=None,
                    infrastructure_status=infra,
                )
            return BusinessObservation(
                invariant_code=invariant.invariant_code,
                service_name=invariant.primary_service,
                workflow=invariant.workflow,
                workflow_ref=None,
                observed_at=now,
                data={},
                source_type="RO_DB_VIEW",
                external_ref=f"blocked://ro-db-approval-required/{invariant.invariant_code}",
                http_status=None,
                infrastructure_status=infra,
            )

        if invariant.invariant_code == "INV-06":
            url = f"{self.gateway_base_url}/api/bookings/internal/active-count"
            try:
                with httpx.Client(timeout=self.timeout_sec) as client:
                    resp = client.get(url)
                return BusinessObservation(
                    invariant_code="INV-06",
                    service_name="api-gateway",
                    workflow="gateway_security",
                    workflow_ref="GET /api/bookings/internal/active-count",
                    observed_at=now,
                    data={"gateway_internal_http_status": resp.status_code},
                    source_type="LIVE_API",
                    external_ref=redact_text(url),
                    http_status=resp.status_code,
                    infrastructure_status=infra,
                )
            except Exception:
                return BusinessObservation(
                    invariant_code="INV-06",
                    service_name="api-gateway",
                    workflow="gateway_security",
                    workflow_ref="GET /api/bookings/internal/active-count",
                    observed_at=now,
                    data={},
                    source_type="LIVE_API",
                    external_ref=redact_text(url),
                    http_status=None,
                    infrastructure_status=infra,
                )

        if invariant.invariant_code == "INV-08":
            if self.db_evidence is not None and self.db_evidence.is_enabled:
                data, ext_ref, _ = self.db_evidence.collect_observation_data("INV-08")
                if data:
                    return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", "ro-db-showtimes", now, data, "RO_DB_VIEW", redact_text(ext_ref), None, infra)
            return self._collect_showtime_overlap(now, infra)

        if invariant.invariant_code == "INV-09":
            if self.db_evidence is not None and self.db_evidence.is_enabled:
                data, ext_ref, _ = self.db_evidence.collect_observation_data("INV-09")
                if data:
                    return BusinessObservation("INV-09", "booking-service", "review", "ro-db-reviews", now, data, "RO_DB_VIEW", redact_text(ext_ref), None, infra)
            return self._collect_review_bounds(now, infra)

        return BusinessObservation(
            invariant_code=invariant.invariant_code,
            service_name=invariant.primary_service,
            workflow=invariant.workflow,
            workflow_ref=None,
            observed_at=now,
            data={},
            source_type="LIVE_API",
            infrastructure_status=infra,
        )

    def _collect_showtime_overlap(self, now: datetime, infra: str) -> BusinessObservation:
        movies_url = f"{self.gateway_base_url}/api/catalog/movies/featured"
        try:
            with httpx.Client(timeout=self.timeout_sec) as client:
                r = client.get(movies_url)
                if r.status_code != 200:
                    return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", None, now, {}, "LIVE_API", movies_url, r.status_code, infra)
                payload = r.json()
                movies = payload.get("data") if isinstance(payload, dict) else payload
                if not isinstance(movies, list) or not movies:
                    return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", None, now, {}, "LIVE_API", movies_url, r.status_code, infra)
                # Inspect up to 3 featured movies (read-only) to avoid load
                intervals: list[dict[str, Any]] = []
                for mv in movies[:3]:
                    mid = mv.get("id")
                    if mid is None:
                        continue
                    mr = client.get(f"{self.gateway_base_url}/api/catalog/movies/{mid}")
                    if mr.status_code != 200:
                        continue
                    mdata = (mr.json().get("data") if isinstance(mr.json(), dict) else None) or {}
                    for st in mdata.get("showtimes") or []:
                        if st.get("showDateTime") and st.get("endDateTime"):
                            intervals.append(
                                {
                                    "group_key": f"{st.get('theaterId')}:{st.get('screenName')}:{str(st['showDateTime'])[:10]}",
                                    "start": str(st["showDateTime"]),
                                    "end": str(st["endDateTime"]),
                                }
                            )
                if not intervals:
                    # Endpoint does not expose endDateTime -> honestly report INSUFFICIENT_EVIDENCE
                    return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", "featured-movies", now, {}, "LIVE_API", movies_url, r.status_code, infra)
                return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", "featured-movies", now, {"showtime_intervals": intervals}, "LIVE_API", movies_url, r.status_code, infra)
        except Exception:
            return BusinessObservation("INV-08", "catalog-service", "catalog_showtime", None, now, {}, "LIVE_API", movies_url, None, infra)

    def _collect_review_bounds(self, now: datetime, infra: str) -> BusinessObservation:
        movies_url = f"{self.gateway_base_url}/api/catalog/movies/featured"
        try:
            with httpx.Client(timeout=self.timeout_sec) as client:
                r = client.get(movies_url)
                if r.status_code != 200:
                    return BusinessObservation("INV-09", "booking-service", "review", None, now, {}, "LIVE_API", movies_url, r.status_code, infra)
                payload = r.json()
                movies = payload.get("data") if isinstance(payload, dict) else payload
                if not isinstance(movies, list) or not movies:
                    return BusinessObservation("INV-09", "booking-service", "review", None, now, {}, "LIVE_API", movies_url, r.status_code, infra)
                ratings_ok = True
                seen_bookings: set[Any] = set()
                dup_count = 0
                reviews_seen = 0
                for mv in movies[:3]:
                    mid = mv.get("id")
                    if mid is None:
                        continue
                    rr = client.get(f"{self.gateway_base_url}/api/bookings/movies/{mid}/reviews")
                    if rr.status_code != 200:
                        continue
                    rdata = rr.json().get("data") if isinstance(rr.json(), dict) else {}
                    rev_list = rdata.get("reviews") if isinstance(rdata, dict) else None
                    if not isinstance(rev_list, list):
                        continue
                    for rev in rev_list:
                        reviews_seen += 1
                        rating = rev.get("rating")
                        if rating is None or not (1 <= float(rating) <= 5):
                            ratings_ok = False
                        bid = rev.get("bookingId")
                        if bid is not None:
                            if bid in seen_bookings:
                                dup_count += 1
                            seen_bookings.add(bid)
                if reviews_seen == 0:
                    # No review rows exposed yet -> INSUFFICIENT_EVIDENCE (never fake PASSED!)
                    return BusinessObservation("INV-09", "booking-service", "review", "featured-movies", now, {}, "LIVE_API", movies_url, r.status_code, infra)
                return BusinessObservation(
                    "INV-09",
                    "booking-service",
                    "review",
                    "featured-movies",
                    now,
                    {"ratings_in_bounds": ratings_ok, "duplicate_booking_reviews": dup_count},
                    "LIVE_API",
                    movies_url,
                    r.status_code,
                    infra,
                )
        except Exception:
            return BusinessObservation("INV-09", "booking-service", "review", None, now, {}, "LIVE_API", movies_url, None, infra)
