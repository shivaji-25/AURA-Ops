from __future__ import annotations

import json
import random
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import pymysql

from .config import WorkloadConfig
from .safety import assert_isolated_test_schema, assert_synthetic_email


class IsolatedSyntheticSeeder:
    """Deterministic, idempotent synthetic CineBook dataset generator for aura_test_cinebook_* only."""

    def __init__(self, cfg: WorkloadConfig, *, admin_conn: pymysql.Connection | None = None) -> None:
        self.cfg = cfg
        self._conn = admin_conn
        for suffix in ("auth", "catalog", "booking", "payment", "admin"):
            assert_isolated_test_schema(f"{cfg.schema_prefix}{suffix}")

    def _s(self, suffix: str) -> str:
        name = f"{self.cfg.schema_prefix}{suffix}"
        assert_isolated_test_schema(name)
        return name

    def generate_plan(self) -> dict[str, Any]:
        """Pure deterministic generation plan (used for dry-run and actual seeding)."""
        rng = random.Random(self.cfg.seed)
        now_dt = datetime(2026, 12, 26, 10, 0, 0)
        base_date = date(2026, 12, 28)

        customers = [
            {
                "cust_id": 1000 + i,
                "cust_name": f"Synth Customer {i}",
                "email": f"cust{i}.{self.cfg.run_id.lower()}@aura-test.invalid",
                "phone": f"+91-00000{10000 + i}",
                "is_verified": 1,
            }
            for i in range(1, self.cfg.customers + 1)
        ]
        for c in customers:
            assert_synthetic_email(c["email"])

        owners = [
            {
                "owner_id": 2000 + i,
                "name": f"Synth Owner {i}",
                "email": f"owner{i}.{self.cfg.run_id.lower()}@aura-test.invalid",
                "is_active": 1 if i == 1 else 0,  # 1 active + 1 inactive for INV-07
            }
            for i in range(1, self.cfg.owners + 1)
        ]
        for o in owners:
            assert_synthetic_email(o["email"])

        theaters = [
            {
                "theater_id": 3000 + i,
                "owner_id": owners[0]["owner_id"],
                "theater_name": f"Synth Cineplex {i}",
                "location": f"Sector {i}, TestCity",
                "city": "TestCity",
                "total_seats": 40,
                "is_active": 1,
            }
            for i in range(1, self.cfg.theaters + 1)
        ]

        durations = ["120 min", "2h 15m", "135", "110 min", "2h 05m"]
        movies = [
            {
                "movie_id": 4000 + i,
                "theater_id": theaters[(i - 1) % len(theaters)]["theater_id"],
                "title": f"Synth Movie {i} [{self.cfg.run_id}]",
                "duration": durations[(i - 1) % len(durations)],
                "genre": "Sci-Fi",
                "language": "English",
                "is_active": 1,
            }
            for i in range(1, self.cfg.movies + 1)
        ]

        layouts = []
        seat_cats = []
        layout_cfg = [
            {"row": "A", "category": "GOLD", "seatCount": 20},
            {"row": "B", "category": "SILVER", "seatCount": 20},
        ]
        for i in range(1, self.cfg.screens + 1):
            th = theaters[(i - 1) % len(theaters)]
            scr = f"Screen {(i - 1) % 2 + 1}"
            layouts.append(
                {
                    "layout_id": 5000 + i,
                    "theater_id": th["theater_id"],
                    "screen_name": scr,
                    "row_count": 2,
                    "total_seat_count": 40,
                    "layout_json": json.dumps(layout_cfg),
                }
            )
            for idx_cat, cat in enumerate(("GOLD", "SILVER"), start=1):
                seat_cats.append(
                    {
                        "cat_id": 5500 + (i * 10) + idx_cat,
                        "theater_id": th["theater_id"],
                        "screen_name": scr,
                        "category": cat,
                        "price": 300.00 if cat == "GOLD" else 200.00,
                        "sort_order": idx_cat,
                    }
                )

        # Non-overlapping showtimes (3-hour spacing per screen/date)
        showtimes = []
        for i in range(1, self.cfg.showtimes + 1):
            mv = movies[(i - 1) % len(movies)]
            scr = f"Screen {(i - 1) % 2 + 1}"
            day_offset = (i - 1) // 3
            slot_hour = 10 + ((i - 1) % 3) * 4  # 10:00, 14:00, 18:00
            showtimes.append(
                {
                    "showtime_id": 6000 + i,
                    "movie_id": mv["movie_id"],
                    "screen": scr,
                    "show_date": base_date + timedelta(days=day_offset),
                    "show_time": time(slot_hour, 0, 0),
                }
            )

        bookings = []
        seat_locks = []
        payment_orders = []
        reviews = []

        for i in range(1, self.cfg.bookings + 1):
            cust = customers[(i - 1) % len(customers)]
            st = showtimes[(i - 1) % len(showtimes)]
            mv = next(m for m in movies if m["movie_id"] == st["movie_id"])
            th = next(t for t in theaters if t["theater_id"] == mv["theater_id"])
            grp = f"GRP-{self.cfg.run_id[:6]}-{i:03d}"
            seat = f"A{i}"
            ref = f"{grp}_{seat}"
            is_cancelled = i > (self.cfg.bookings - self.cfg.cancellations)
            b_status = "CANCELLED" if is_cancelled else "CONFIRMED"
            bookings.append(
                {
                    "booking_id": 7000 + i,
                    "booking_group": grp,
                    "booking_ref": ref,
                    "cust_id": cust["cust_id"],
                    "movie_id": mv["movie_id"],
                    "movie_title": mv["title"],
                    "theater_id": th["theater_id"],
                    "theater_name": th["theater_name"],
                    "screen": st["screen"],
                    "showtime_id": st["showtime_id"],
                    "show_date": st["show_date"],
                    "show_time": st["show_time"],
                    "seat_no": seat,
                    "seat_category": "GOLD",
                    "amount": 300.00,
                    "status": b_status,
                    "created_at": now_dt,
                }
            )
            if not is_cancelled:
                seat_locks.append(
                    {
                        "showtime_id": st["showtime_id"],
                        "seat_no": seat,
                        "booking_group": grp,
                        "booking_id": 7000 + i,
                        "locked_at": now_dt,
                    }
                )

            if i <= self.cfg.payments:
                payment_orders.append(
                    {
                        "payment_order_id": 8000 + i,
                        "razorpay_order_id": f"order_test_{self.cfg.run_id}_{i}",
                        "razorpay_payment_id": f"pay_test_{self.cfg.run_id}_{i}",
                        "refund_id": None,
                        "cust_id": cust["cust_id"],
                        "cust_email": cust["email"],
                        "cust_name": cust["cust_name"],
                        "movie_id": mv["movie_id"],
                        "showtime_id": st["showtime_id"],
                        "seats": seat,
                        "amount_paise": 30000,
                        "booking_group": grp,
                        "status": "PAID",
                        "created_at": now_dt,
                    }
                )
            elif i <= self.cfg.payments + self.cfg.refunds:
                payment_orders.append(
                    {
                        "payment_order_id": 8000 + i,
                        "razorpay_order_id": f"order_test_{self.cfg.run_id}_{i}",
                        "razorpay_payment_id": f"pay_test_{self.cfg.run_id}_{i}",
                        "refund_id": f"rfnd_test_{self.cfg.run_id}_{i}",
                        "cust_id": cust["cust_id"],
                        "cust_email": cust["email"],
                        "cust_name": cust["cust_name"],
                        "movie_id": mv["movie_id"],
                        "showtime_id": st["showtime_id"],
                        "seats": seat,
                        "amount_paise": 30000,
                        "booking_group": grp,
                        "status": "REFUNDED",
                        "created_at": now_dt,
                    }
                )

            if i <= self.cfg.reviews and not is_cancelled:
                reviews.append(
                    {
                        "review_id": 9000 + i,
                        "booking_id": 7000 + i,
                        "cust_id": cust["cust_id"],
                        "cust_name": cust["cust_name"],
                        "movie_id": mv["movie_id"],
                        "rating": rng.randint(3, 5),
                        "review_text": f"Synthetic review {i} ({self.cfg.run_id})",
                        "created_at": now_dt,
                    }
                )

        settlements = [
            {
                "settlement_id": 9500 + i,
                "owner_id": owners[0]["owner_id"],
                "amount": 1000.00,
                "status": "PAID",
                "notes": f"Synthetic settlement {i} ({self.cfg.run_id})",
                "created_at": now_dt,
            }
            for i in range(1, self.cfg.settlements + 1)
        ]

        return {
            "run_id": self.cfg.run_id,
            "seed": self.cfg.seed,
            "customers": customers,
            "owners": owners,
            "theaters": theaters,
            "movies": movies,
            "layouts": layouts,
            "seat_cats": seat_cats,
            "showtimes": showtimes,
            "bookings": bookings,
            "seat_locks": seat_locks,
            "payment_orders": payment_orders,
            "reviews": reviews,
            "settlements": settlements,
        }

    def seed(self) -> dict[str, int]:
        plan = self.generate_plan()
        counts = {k: len(v) for k, v in plan.items() if isinstance(v, list)}
        if self.cfg.dry_run:
            return counts
        if self._conn is None:
            raise RuntimeError("admin_conn required when dry_run=False")

        self.cleanup()
        with self._conn.cursor() as cur:
            for c in plan["customers"]:
                cur.execute(
                    f"INSERT INTO `{self._s('auth')}`.customer (cust_id, cust_name, email, phone, is_verified, created_at) VALUES (%s,%s,%s,%s,%s,NOW(6))",
                    (c["cust_id"], c["cust_name"], c["email"], c["phone"], c["is_verified"]),
                )
            for o in plan["owners"]:
                cur.execute(
                    f"INSERT INTO `{self._s('auth')}`.theater_owner (owner_id, name, email, is_active, created_at) VALUES (%s,%s,%s,%s,NOW(6))",
                    (o["owner_id"], o["name"], o["email"], o["is_active"]),
                )
            for t in plan["theaters"]:
                cur.execute(
                    f"INSERT INTO `{self._s('catalog')}`.theater (theater_id, owner_id, theater_name, location, city, total_seats, is_active, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,NOW(6))",
                    (t["theater_id"], t["owner_id"], t["theater_name"], t["location"], t["city"], t["total_seats"], t["is_active"]),
                )
            for m in plan["movies"]:
                cur.execute(
                    f"INSERT INTO `{self._s('catalog')}`.movie (movie_id, theater_id, title, duration, genre, language, is_active, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,NOW(6))",
                    (m["movie_id"], m["theater_id"], m["title"], m["duration"], m["genre"], m["language"], m["is_active"]),
                )
            for l in plan["layouts"]:
                cur.execute(
                    f"INSERT INTO `{self._s('catalog')}`.screen_layout (layout_id, theater_id, screen_name, row_count, total_seat_count, layout_json, created_at) VALUES (%s,%s,%s,%s,%s,%s,NOW(6))",
                    (l["layout_id"], l["theater_id"], l["screen_name"], l["row_count"], l["total_seat_count"], l["layout_json"]),
                )
            for sc in plan["seat_cats"]:
                cur.execute(
                    f"INSERT INTO `{self._s('catalog')}`.seat_category (cat_id, theater_id, screen_name, category, price, sort_order) VALUES (%s,%s,%s,%s,%s,%s)",
                    (sc["cat_id"], sc["theater_id"], sc["screen_name"], sc["category"], sc["price"], sc["sort_order"]),
                )
            for st in plan["showtimes"]:
                cur.execute(
                    f"INSERT INTO `{self._s('catalog')}`.showtime (showtime_id, movie_id, screen, show_date, show_time, created_at) VALUES (%s,%s,%s,%s,%s,NOW(6))",
                    (st["showtime_id"], st["movie_id"], st["screen"], st["show_date"], st["show_time"]),
                )
            for b in plan["bookings"]:
                cur.execute(
                    f"INSERT INTO `{self._s('booking')}`.booking (booking_id, booking_group, booking_ref, cust_id, movie_id, movie_title, theater_id, theater_name, screen, showtime_id, show_date, show_time, seat_no, seat_category, amount, status, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (b["booking_id"], b["booking_group"], b["booking_ref"], b["cust_id"], b["movie_id"], b["movie_title"], b["theater_id"], b["theater_name"], b["screen"], b["showtime_id"], b["show_date"], b["show_time"], b["seat_no"], b["seat_category"], b["amount"], b["status"], b["created_at"]),
                )
            for sl in plan["seat_locks"]:
                cur.execute(
                    f"INSERT INTO `{self._s('booking')}`.seat_lock (showtime_id, seat_no, booking_group, booking_id, locked_at) VALUES (%s,%s,%s,%s,%s)",
                    (sl["showtime_id"], sl["seat_no"], sl["booking_group"], sl["booking_id"], sl["locked_at"]),
                )
            for po in plan["payment_orders"]:
                cur.execute(
                    f"INSERT INTO `{self._s('payment')}`.payment_order (payment_order_id, razorpay_order_id, razorpay_payment_id, refund_id, failure_reason, cust_id, cust_email, cust_name, movie_id, showtime_id, seats, amount_paise, booking_group, status, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (po["payment_order_id"], po["razorpay_order_id"], po["razorpay_payment_id"], po["refund_id"], "Simulated confirm-paid failure" if po["status"] == "REFUNDED" else None, po["cust_id"], po["cust_email"], po["cust_name"], po["movie_id"], po["showtime_id"], po["seats"], po["amount_paise"], po["booking_group"], po["status"], po["created_at"], po["created_at"]),
                )
            for rv in plan["reviews"]:
                cur.execute(
                    f"INSERT INTO `{self._s('booking')}`.review (review_id, booking_id, cust_id, cust_name, movie_id, rating, review_text, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (rv["review_id"], rv["booking_id"], rv["cust_id"], rv["cust_name"], rv["movie_id"], rv["rating"], rv["review_text"], rv["created_at"]),
                )
            cur.execute(
                f"INSERT INTO `{self._s('admin')}`.commission_config (id, commission_pct) VALUES (1, 10.00)",
            )
            for s in plan["settlements"]:
                cur.execute(
                    f"INSERT INTO `{self._s('admin')}`.settlement (settlement_id, owner_id, amount, status, notes, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                    (s["settlement_id"], s["owner_id"], s["amount"], s["status"], s["notes"], s["created_at"]),
                )
        self._conn.commit()
        return counts

    def cleanup(self) -> None:
        if self.cfg.dry_run or self._conn is None:
            return
        with self._conn.cursor() as cur:
            for tbl in (
                f"`{self._s('booking')}`.review",
                f"`{self._s('booking')}`.seat_lock",
                f"`{self._s('booking')}`.booking",
                f"`{self._s('payment')}`.payment_order",
                f"`{self._s('admin')}`.settlement",
                f"`{self._s('admin')}`.commission_config",
                f"`{self._s('catalog')}`.showtime",
                f"`{self._s('catalog')}`.seat_category",
                f"`{self._s('catalog')}`.screen_layout",
                f"`{self._s('catalog')}`.movie",
                f"`{self._s('catalog')}`.theater",
                f"`{self._s('auth')}`.theater_owner",
                f"`{self._s('auth')}`.customer",
            ):
                cur.execute(f"DELETE FROM {tbl}")
        self._conn.commit()
