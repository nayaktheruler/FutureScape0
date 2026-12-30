from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter with bounded memory pruning.

    Note: Use Redis-backed distributed rate limiting when running multiple API replicas.
    """

    def __init__(self, max_buckets: int = 5000):
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._max_buckets = max_buckets
        self._ops = 0

    def _prune_stale(self, cutoff: float) -> None:
        empty_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
        for k in empty_keys:
            self._buckets.pop(k, None)

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._ops += 1
            if self._ops % 500 == 0 or len(self._buckets) > self._max_buckets:
                self._prune_stale(now - 600.0)
            dq = self._buckets[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": f"Rate limit exceeded ({max_requests} requests per {window_seconds}s). Please retry shortly.",
                    },
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._ops = 0


rate_limiter = SlidingWindowRateLimiter()
