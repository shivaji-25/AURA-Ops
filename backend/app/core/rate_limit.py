from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Lightweight in-memory per-key sliding-window rate limiter (zero extra infra)."""

    def __init__(self, *, max_requests: int, window_sec: int) -> None:
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_sec
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(bucket[0] + self.window_sec - now))
                return False, retry_after
            bucket.append(now)
            # Evict idle keys periodically to keep memory bounded
            if len(self._hits) > 2048:
                stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    self._hits.pop(k, None)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_key(request: Request, scope: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{scope}:{host}"


def enforce_rate_limit(limiter: SlidingWindowRateLimiter, request: Request, scope: str) -> None:
    allowed, retry_after = limiter.check(client_key(request, scope))
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for '{scope}'. Retry after {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


# Shared configurable limiters (can be adjusted/reset in tests via .reset()).
login_limiter = SlidingWindowRateLimiter(max_requests=10, window_sec=60)
sensitive_op_limiter = SlidingWindowRateLimiter(max_requests=30, window_sec=60)
