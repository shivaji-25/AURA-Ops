from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger("aura_ops.scheduler")


class DetectionScheduler:
    """Lightweight non-overlapping periodic asyncio scheduler (zero extra broker needed)."""

    def __init__(self, *, interval_sec: int, cycle_fn: Callable[[], dict[str, Any]]) -> None:
        self.interval_sec = interval_sec
        self._cycle_fn = cycle_fn
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.cycles_completed: int = 0
        self.cycles_failed: int = 0
        self.last_run_at: datetime | None = None
        self.last_error: str | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="aura-ops-detection-scheduler")
        logger.info("Detection scheduler started", extra={"operation": "scheduler_start"})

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
        logger.info("Detection scheduler stopped", extra={"operation": "scheduler_stop"})

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            if not self._lock.locked():
                async with self._lock:
                    try:
                        await asyncio.to_thread(self._cycle_fn)
                        self.cycles_completed += 1
                        self.last_run_at = datetime.now(timezone.utc)
                        self.last_error = None
                    except Exception as exc:
                        self.cycles_failed += 1
                        self.last_run_at = datetime.now(timezone.utc)
                        self.last_error = type(exc).__name__
                        logger.warning(f"Detection cycle failed: {type(exc).__name__}")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_sec)
            except asyncio.TimeoutError:
                continue

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "interval_sec": self.interval_sec,
            "cycles_completed": self.cycles_completed,
            "cycles_failed": self.cycles_failed,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
            "last_error": self.last_error,
        }
