from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ..core.redaction import redact_text

# Strict allowlist matching observability/sql/ro_evidence_views_proposal.sql.
# No dynamic table/schema names or raw cinebook_* queries are permitted.
ALLOWED_RO_VIEWS: frozenset[str] = frozenset(
    {
        "v_inv01_booking_seat_lock",
        "v_inv01_orphan_seat_locks",
        "v_inv02_booking_group_consistency",
        "v_inv03_paid_order_match",
        "v_inv04_refund_state_check",
        "v_inv05_cancelled_showtimes",
        "v_inv07_inactive_owner_ids",
        "v_inv08_showtime_intervals",
        "v_inv09_review_integrity",
        "v_inv10_settlement_totals",
        "v_inv11_screen_layout_integrity",
    }
)

_BOOKING_REF_RE = re.compile(r"^BK-[A-Z0-9-]{4,}$")
_DURATION_HM_RE = re.compile(r"(?:(\d+)\s*h(?:ours?|rs?)?)?\s*(?:(\d+)\s*m(?:in(?:utes?)?)?)?$", re.IGNORECASE)


def parse_movie_duration_minutes(raw: Any) -> int | None:
    """Safely parse cinebook_catalog.movie.duration (varchar(20)) into positive minutes."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s.isdigit():
        val = int(s)
        return val if 1 <= val <= 600 else None
    m = _DURATION_HM_RE.match(s)
    if m and (m.group(1) or m.group(2)):
        hours = int(m.group(1) or 0)
        mins = int(m.group(2) or 0)
        total = hours * 60 + mins
        return total if 1 <= total <= 600 else None
    num = re.search(r"(\d+)", s)
    if num and "min" in s.lower():
        val = int(num.group(1))
        return val if 1 <= val <= 600 else None
    return None


@dataclass(frozen=True)
class DbViewResult:
    view_name: str
    available: bool
    rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


class ReadOnlyEvidenceDbAdapter:
    """Bounded, read-only SQLAlchemy adapter restricted exclusively to aura_ops_ro_views."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        host: str = "127.0.0.1",
        port: int = 3307,
        username: str = "aura_ops_ro",
        password: str = "",
        database: str = "aura_ops_ro_views",
        query_timeout_seconds: float = 5.0,
        engine: Engine | None = None,
    ) -> None:
        self.enabled = bool(enabled)
        self.host = host
        self.port = port
        self.username = username
        self._password = password
        self.database = database
        self.query_timeout_seconds = max(0.5, min(float(query_timeout_seconds), 30.0))
        self._engine: Engine | None = engine

    @property
    def is_enabled(self) -> bool:
        return self.enabled and (self._engine is not None or bool(self._password))

    def _get_engine(self) -> Engine | None:
        if not self.is_enabled:
            return None
        if self._engine is None:
            user_enc = quote_plus(self.username)
            pw_enc = quote_plus(self._password)
            url = f"mysql+pymysql://{user_enc}:{pw_enc}@{self.host}:{int(self.port)}/{self.database}?charset=utf8mb4"
            self._engine = create_engine(
                url,
                pool_size=2,
                max_overflow=1,
                pool_timeout=5,
                pool_pre_ping=True,
                connect_args={
                    "connect_timeout": max(2, int(self.query_timeout_seconds)),
                    "read_timeout": max(2, int(self.query_timeout_seconds)),
                },
            )
        return self._engine

    def query_view(self, view_name: str, *, limit: int = 200) -> DbViewResult:
        """Query an allowlisted read-only view with bounded LIMIT and timeout."""
        if view_name not in ALLOWED_RO_VIEWS:
            raise ValueError(f"View '{view_name}' is not in ALLOWED_RO_VIEWS.")
        engine = self._get_engine()
        if engine is None:
            return DbViewResult(view_name=view_name, available=False, error="RO_EVIDENCE_DISABLED")
        bounded_limit = max(1, min(int(limit), 500))
        timeout_ms = int(self.query_timeout_seconds * 1000)
        try:
            with engine.connect() as conn:
                if "mysql" in engine.dialect.name.lower():
                    try:
                        conn.execute(text("SET SESSION MAX_EXECUTION_TIME = :ms"), {"ms": timeout_ms})
                    except Exception:
                        pass
                res = conn.execute(text(f"SELECT * FROM `{view_name}` LIMIT :lim"), {"lim": bounded_limit})
                cols = list(res.keys())
                rows = [dict(zip(cols, row)) for row in res.fetchall()]
                return DbViewResult(view_name=view_name, available=True, rows=rows)
        except Exception as exc:
            return DbViewResult(view_name=view_name, available=False, error=redact_text(str(exc)))

    def collect_observation_data(self, invariant_code: str) -> tuple[dict[str, Any], str, str]:
        """Collect sanitized, condition-aligned evidence dict + (external_ref, detail_note) for an invariant."""
        if not self.is_enabled:
            return {}, f"blocked://ro-db-disabled/{invariant_code}", "Read-only DB evidence adapter disabled."

        if invariant_code == "INV-01":
            b_res = self.query_view("v_inv01_booking_seat_lock")
            o_res = self.query_view("v_inv01_orphan_seat_locks")
            if not b_res.available or not o_res.available:
                return {}, f"ro_db://unavailable/{invariant_code}", b_res.error or o_res.error or "DB unavailable"
            if not b_res.rows and not o_res.rows:
                return {}, "ro_db://v_inv01_booking_seat_lock#empty", "No booking or seat_lock rows present."
            all_consistent = all(int(r.get("is_consistent") or 0) == 1 for r in b_res.rows) and len(o_res.rows) == 0
            pairs = [
                [r.get("showtime_id"), r.get("seat_no") or r.get("seat_label")]
                for r in b_res.rows
                if r.get("showtime_id") is not None and (r.get("seat_no") or r.get("seat_label")) is not None
            ]
            return (
                {
                    "booking_confirmed": True,
                    "booking_record_exists": len(o_res.rows) == 0,
                    "seat_lock_consistent": all_consistent,
                    "seat_locks": pairs,
                    "checked_rows": len(b_res.rows),
                    "orphan_locks": len(o_res.rows),
                },
                "ro_db://aura_ops_ro_views/v_inv01_booking_seat_lock",
                f"Checked {len(b_res.rows)} booking-seat rows and {len(o_res.rows)} orphan locks.",
            )

        if invariant_code == "INV-02":
            res = self.query_view("v_inv02_booking_group_consistency")
            if not res.available:
                return {}, "ro_db://unavailable/INV-02", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv02_booking_group_consistency#empty", "No booking group rows present."
            bad_group = next((r for r in res.rows if int(r.get("distinct_statuses") or 0) != 1), None)
            bad_ref = next((r for r in res.rows if not int(r.get("ref_format_valid") or 0)), None)
            statuses = ["CONFIRMED", "INCONSISTENT"] if bad_group else ["CONFIRMED"]
            return (
                {
                    "booking_group_present": True,
                    "booking_group_statuses": statuses,
                    "booking_ref_format_valid": bad_ref is None,
                    "checked_groups": len(res.rows),
                },
                "ro_db://aura_ops_ro_views/v_inv02_booking_group_consistency",
                f"Checked {len(res.rows)} booking groups.",
            )

        if invariant_code == "INV-03":
            res = self.query_view("v_inv03_paid_order_match")
            if not res.available:
                return {}, "ro_db://unavailable/INV-03", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv03_paid_order_match#empty", "No PAID payment_order rows present."
            bad = next(
                (
                    r
                    for r in res.rows
                    if not int(r.get("has_payment_id") or 0)
                    or not int(r.get("booking_group_exists") or 0)
                    or int(r.get("amount_paise") or 0) != int(r.get("booking_total_paise") or 0)
                    or int(r.get("amount_paise") or 0) <= 0
                ),
                None,
            )
            return (
                {
                    "payment_status_paid": True,
                    "razorpay_payment_id": None if (bad and not int(bad.get("has_payment_id") or 0)) else "present",
                    "booking_group_exists": not (bad and not int(bad.get("booking_group_exists") or 0)),
                    "amount_matches_quote_paise": not (bad and int(bad.get("amount_paise") or 0) != int(bad.get("booking_total_paise") or 0)),
                    "checked_orders": len(res.rows),
                },
                "ro_db://aura_ops_ro_views/v_inv03_paid_order_match",
                f"Checked {len(res.rows)} PAID payment orders.",
            )

        if invariant_code == "INV-04":
            res = self.query_view("v_inv04_refund_state_check")
            if not res.available:
                return {}, "ro_db://unavailable/INV-04", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv04_refund_state_check#empty", "No refunded or failed-after-capture payment orders."
            bad = next(
                (r for r in res.rows if r.get("payment_status") != "REFUNDED" or not int(r.get("has_refund_id") or 0)),
                None,
            )
            return (
                {
                    "confirm_paid_failed_after_capture": True,
                    "payment_status": bad.get("payment_status") if bad else "REFUNDED",
                    "refund_id": None if (bad and not int(bad.get("has_refund_id") or 0)) else "present",
                    "checked_rows": len(res.rows),
                },
                "ro_db://aura_ops_ro_views/v_inv04_refund_state_check",
                f"Checked {len(res.rows)} refund-state rows.",
            )

        if invariant_code == "INV-05":
            # Schema verified: cinebook_booking.booking has NO cancelled_at column and BookingService.cancel()
            # emits no cancellation timestamp log; must remain INSUFFICIENT_EVIDENCE honestly.
            res = self.query_view("v_inv05_cancelled_showtimes")
            if not res.available:
                return {}, "ro_db://unavailable/INV-05", res.error or "DB unavailable"
            return (
                {},
                "ro_db://aura_ops_ro_views/v_inv05_cancelled_showtimes#missing-cancelled-at",
                f"View accessible ({len(res.rows)} cancelled rows), but booking lacks cancelled_at timestamp.",
            )

        if invariant_code == "INV-07":
            res = self.query_view("v_inv07_inactive_owner_ids")
            if not res.available:
                return {}, "ro_db://unavailable/INV-07", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv07_inactive_owner_ids#empty", "No inactive theater_owner rows present."
            # DB alone cannot prove whether auth-service issued a JWT without auth log correlation.
            return (
                {},
                "ro_db://aura_ops_ro_views/v_inv07_inactive_owner_ids#needs-auth-log",
                f"Found {len(res.rows)} inactive owner(s); auth JWT issuance log correlation required.",
            )

        if invariant_code == "INV-08":
            res = self.query_view("v_inv08_showtime_intervals")
            if not res.available:
                return {}, "ro_db://unavailable/INV-08", res.error or "DB unavailable"
            intervals: list[dict[str, Any]] = []
            for r in res.rows:
                dur = parse_movie_duration_minutes(r.get("duration_raw"))
                sd = r.get("show_date")
                st = r.get("show_time")
                scr = r.get("screen") or r.get("screen_name")
                if dur is None or sd is None or st is None:
                    continue
                try:
                    start_dt = datetime.fromisoformat(f"{sd}T{str(st).zfill(8)}")
                except ValueError:
                    continue
                end_dt = start_dt + timedelta(minutes=dur)
                intervals.append(
                    {
                        "group_key": f"{r.get('theater_id')}:{scr}:{sd}",
                        "start": start_dt.isoformat(),
                        "end": end_dt.isoformat(),
                    }
                )
            if not intervals:
                return {}, "ro_db://v_inv08_showtime_intervals#empty", "No parseable showtime intervals in DB view."
            return (
                {"showtime_intervals": intervals},
                "ro_db://aura_ops_ro_views/v_inv08_showtime_intervals",
                f"Checked {len(intervals)} showtime interval(s).",
            )

        if invariant_code == "INV-09":
            res = self.query_view("v_inv09_review_integrity")
            if not res.available:
                return {}, "ro_db://unavailable/INV-09", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv09_review_integrity#empty", "Review integrity view returned no rows."
            row = res.rows[0]
            total = int(row.get("total_reviews") or 0)
            if total == 0:
                return {}, "ro_db://v_inv09_review_integrity#empty", "0 review rows present in cinebook_booking.review."
            oob = int(row.get("out_of_bound_ratings") or 0)
            dups = int(row.get("duplicate_booking_reviews") or 0)
            return (
                {
                    "ratings_in_bounds": oob == 0,
                    "duplicate_booking_reviews": dups,
                    "total_reviews": total,
                },
                "ro_db://aura_ops_ro_views/v_inv09_review_integrity",
                f"Checked {total} review(s): {oob} out-of-bounds, {dups} duplicate booking reviews.",
            )

        if invariant_code == "INV-10":
            res = self.query_view("v_inv10_settlement_totals")
            if not res.available:
                return {}, "ro_db://unavailable/INV-10", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv10_settlement_totals#empty", "No settlement rows present."
            enriched = []
            for r in res.rows:
                if r.get("commission_pct") is None:
                    continue
                gross = float(r.get("gross_booking_sales") or 0.0)
                comm = float(r.get("commission_pct") or 0.0)
                owner_share = round(gross * (1.0 - comm / 100.0), 2)
                total_paid = float(r.get("total_paid") or 0.0)
                enriched.append({"total_paid": total_paid, "owner_share": owner_share})
            if not enriched:
                return {}, "ro_db://v_inv10_settlement_totals#missing-commission", "commission_config missing for settlement share check."
            bad = next((x for x in enriched if x["total_paid"] > x["owner_share"]), None)
            sample = bad or enriched[0]
            return (
                {
                    "settlement_present": True,
                    "total_paid": sample["total_paid"],
                    "owner_share": sample["owner_share"],
                    "checked_owners": len(enriched),
                },
                "ro_db://aura_ops_ro_views/v_inv10_settlement_totals",
                f"Checked {len(enriched)} owner settlement totals.",
            )

        if invariant_code == "INV-11":
            res = self.query_view("v_inv11_screen_layout_integrity")
            if not res.available:
                return {}, "ro_db://unavailable/INV-11", res.error or "DB unavailable"
            if not res.rows:
                return {}, "ro_db://v_inv11_screen_layout_integrity#empty", "No screen_layout rows present."
            counts_ok = True
            cats_ok = True
            for r in res.rows:
                defined_raw = str(r.get("defined_categories") or "")
                defined_set = {c.strip().upper() for c in defined_raw.split(",") if c.strip()}
                raw_cfg = r.get("layout_json")
                try:
                    cfg = json.loads(raw_cfg) if isinstance(raw_cfg, str) else raw_cfg
                    if isinstance(cfg, list):
                        calc = sum(int(item.get("seatCount") or item.get("seats") or 0) for item in cfg if isinstance(item, dict))
                        row_cats = {str(item.get("category") or "").strip().upper() for item in cfg if isinstance(item, dict) and item.get("category")}
                        if not row_cats or not row_cats.issubset(defined_set):
                            cats_ok = False
                    elif isinstance(cfg, dict):
                        calc = sum(int(v) for v in cfg.values() if isinstance(v, (int, float)))
                        if not defined_set:
                            cats_ok = False
                    else:
                        calc = -1
                        cats_ok = False
                    if calc != int(r.get("total_seat_count") or 0):
                        counts_ok = False
                except Exception:
                    counts_ok = False
                    cats_ok = False
            return (
                {
                    "screen_layout_present": True,
                    "total_seat_count_matches_layout": counts_ok,
                    "all_row_categories_defined": cats_ok,
                    "checked_layouts": len(res.rows),
                },
                "ro_db://aura_ops_ro_views/v_inv11_screen_layout_integrity",
                f"Checked {len(res.rows)} screen_layout record(s).",
            )

        return {}, f"ro_db://unsupported/{invariant_code}", "No RO DB view mapping for invariant."
