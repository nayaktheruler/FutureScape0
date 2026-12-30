"""Lightweight thread-safe API request, latency, and error telemetry collector.

Stores aggregate counters and a bounded ring-buffer of recent failed request paths
(never stores Authorization headers, cookies, query strings, bodies, or secrets).
"""
from __future__ import annotations

import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict


class RuntimeMetrics:
    def __init__(self, max_recent_errors: int = 50):
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._started_at_iso = datetime.now(timezone.utc).isoformat()
        self._total_requests = 0
        self._status_classes: Counter[str] = Counter()
        self._total_duration_ms = 0.0
        self._max_duration_ms = 0.0
        self._recent_latencies: Deque[float] = deque(maxlen=500)
        self._failed_paths: Counter[str] = Counter()
        self._recent_errors: Deque[Dict[str, Any]] = deque(maxlen=max_recent_errors)

    def record(self, method: str, path: str, status_code: int, duration_ms: float, correlation_id: str = "") -> None:
        with self._lock:
            self._total_requests += 1
            cls = f"{status_code // 100}xx"
            self._status_classes[cls] += 1
            self._total_duration_ms += duration_ms
            if duration_ms > self._max_duration_ms:
                self._max_duration_ms = duration_ms
            self._recent_latencies.append(duration_ms)
            if status_code >= 400:
                key = f"{method} {path}"
                self._failed_paths[key] += 1
                self._recent_errors.append(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "method": method,
                        "path": path,
                        "status": status_code,
                        "duration_ms": duration_ms,
                        "correlation_id": correlation_id,
                    }
                )

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            lats = sorted(self._recent_latencies)
            n = len(lats)
            p50 = round(lats[int(n * 0.50)], 1) if n else 0.0
            p95 = round(lats[min(n - 1, int(n * 0.95))], 1) if n else 0.0
            avg = round(self._total_duration_ms / self._total_requests, 1) if self._total_requests else 0.0
            err_4xx = self._status_classes.get("4xx", 0)
            err_5xx = self._status_classes.get("5xx", 0)
            error_rate = round(((err_4xx + err_5xx) / self._total_requests) * 100, 2) if self._total_requests else 0.0
            return {
                "started_at": self._started_at_iso,
                "uptime_seconds": round(time.monotonic() - self._started_at, 1),
                "total_requests": self._total_requests,
                "status_classes": dict(self._status_classes),
                "error_rate_pct": error_rate,
                "latency_ms": {
                    "avg": avg,
                    "p50": p50,
                    "p95": p95,
                    "max": round(self._max_duration_ms, 1),
                },
                "top_failed_endpoints": [
                    {"endpoint": ep, "count": cnt}
                    for ep, cnt in self._failed_paths.most_common(10)
                ],
                "recent_errors": list(self._recent_errors)[-20:],
            }


metrics = RuntimeMetrics()
