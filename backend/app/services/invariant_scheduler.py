from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("aura_ops.invariant_scheduler")

_MYSQL_LOCK_NAME = "aura_ops_invariant_scheduler"


def try_acquire_db_lock(db: Session, lock_name: str = _MYSQL_LOCK_NAME) -> bool:
    """Acquire non-blocking cross-process advisory lock on MySQL; no-op True on SQLite."""
    dialect = (db.bind.dialect.name if db.bind is not None else "").lower()
    if "mysql" not in dialect:
        return True
    res = db.execute(text("SELECT GET_LOCK(:name, 0)"), {"name": lock_name}).scalar()
    return res == 1


def release_db_lock(db: Session, lock_name: str = _MYSQL_LOCK_NAME) -> None:
    dialect = (db.bind.dialect.name if db.bind is not None else "").lower()
    if "mysql" not in dialect:
        return
    try:
        db.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
    except Exception:
        pass


class InvariantScheduler:
    """Bounded, non-overlapping, cross-process-safe periodic behavioral invariant scheduler."""

    def __init__(
        self,
        *,
        interval_sec: int,
        cycle_fn: Callable[[], dict[str, Any]],
        enabled: bool = True,
        timeout_sec: float = 30.0,
        max_consecutive_errors: int = 5,
        history_size: int = 25,
    ) -> None:
        if interval_sec < 1:
            raise ValueError("interval_sec must be >= 1")
        self.interval_sec = interval_sec
        self.enabled = enabled
        self.timeout_sec = timeout_sec
        self.max_consecutive_errors = max_consecutive_errors
        self._cycle_fn = cycle_fn
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.cycles_completed: int = 0
        self.cycles_failed: int = 0
        self.cycles_skipped: int = 0
        self.consecutive_errors: int = 0
        self.paused_due_to_errors: bool = False
        self.last_run_at: datetime | None = None
        self.last_error: str | None = None
        self._history: deque[dict[str, Any]] = deque(maxlen=history_size)

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if not self.enabled or self.running:
            return
        self._stop_event.clear()
        self.paused_due_to_errors = False
        self.consecutive_errors = 0
        self._task = asyncio.create_task(self._loop(), name="aura-ops-invariant-scheduler")
        logger.info("Invariant scheduler started", extra={"operation": "invariant_scheduler_start"})

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        logger.info("Invariant scheduler stopped", extra={"operation": "invariant_scheduler_stop"})

    async def run_once(self) -> dict[str, Any]:
        """Execute a single bounded, overlap-guarded cycle and append scheduling history."""
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        if self._lock.locked():
            self.cycles_skipped += 1
            entry = {
                "started_at": started.isoformat(),
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "duration_ms": 0.0,
                "status": "SKIPPED",
                "skipped_reason": "OVERLAP_LOCKED",
                "evaluated_count": 0,
                "failed_count": 0,
                "insufficient_count": 0,
                "error": None,
            }
            self._history.appendleft(entry)
            return entry

        async with self._lock:
            try:
                summary = await asyncio.wait_for(asyncio.to_thread(self._cycle_fn), timeout=self.timeout_sec)
                dur = round((time.perf_counter() - t0) * 1000.0, 2)
                finished = datetime.now(timezone.utc)
                self.last_run_at = finished
                if summary.get("skipped_reason"):
                    self.cycles_skipped += 1
                    entry = {
                        "started_at": started.isoformat(),
                        "finished_at": finished.isoformat(),
                        "duration_ms": dur,
                        "status": "SKIPPED",
                        "skipped_reason": str(summary["skipped_reason"]),
                        "evaluated_count": 0,
                        "failed_count": 0,
                        "insufficient_count": 0,
                        "error": None,
                    }
                else:
                    self.cycles_completed += 1
                    self.consecutive_errors = 0
                    self.last_error = None
                    entry = {
                        "started_at": started.isoformat(),
                        "finished_at": finished.isoformat(),
                        "duration_ms": dur,
                        "status": "SUCCESS",
                        "skipped_reason": None,
                        "evaluated_count": int(summary.get("evaluated_count", 0)),
                        "failed_count": int(summary.get("failed_count", 0)),
                        "insufficient_count": int(summary.get("insufficient_count", 0)),
                        "error": None,
                    }
                self._history.appendleft(entry)
                return entry
            except asyncio.TimeoutError:
                err_name = "TimeoutError"
            except Exception as exc:
                err_name = type(exc).__name__

            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            finished = datetime.now(timezone.utc)
            self.cycles_failed += 1
            self.consecutive_errors += 1
            self.last_run_at = finished
            self.last_error = err_name
            if self.consecutive_errors >= self.max_consecutive_errors:
                self.paused_due_to_errors = True
            entry = {
                "started_at": started.isoformat(),
                "finished_at": finished.isoformat(),
                "duration_ms": dur,
                "status": "FAILED",
                "skipped_reason": None,
                "evaluated_count": 0,
                "failed_count": 0,
                "insufficient_count": 0,
                "error": err_name,
            }
            self._history.appendleft(entry)
            logger.warning(f"Invariant scheduler cycle failed: {err_name}")
            return entry

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            await self.run_once()
            if self.paused_due_to_errors:
                logger.warning("Invariant scheduler paused after max consecutive errors.")
                break
            backoff_mult = min(4, 2 ** self.consecutive_errors) if self.consecutive_errors > 0 else 1
            wait_sec = self.interval_sec * backoff_mult
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=wait_sec)
            except asyncio.TimeoutError:
                continue

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "running": self.running,
            "paused_due_to_errors": self.paused_due_to_errors,
            "interval_sec": self.interval_sec,
            "timeout_sec": self.timeout_sec,
            "max_consecutive_errors": self.max_consecutive_errors,
            "cycles_completed": self.cycles_completed,
            "cycles_failed": self.cycles_failed,
            "cycles_skipped": self.cycles_skipped,
            "consecutive_errors": self.consecutive_errors,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
            "last_error": self.last_error,
            "history": list(self._history),
        }
