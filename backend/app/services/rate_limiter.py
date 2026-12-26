"""Concurrency-safe sliding-window rate limiter for single-instance deployment."""

import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Enforces at most `max_requests` per `window_seconds` per key (user_id)."""

    def __init__(self, max_requests: int = 5, window_seconds: float = 10.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._events: dict[int, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, user_id: int) -> tuple[bool, float]:
        """Return (allowed, retry_after_seconds). Records the attempt only when allowed."""
        now = time.monotonic()
        cutoff = now - self._window_seconds

        with self._lock:
            bucket = self._events[user_id]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_requests:
                retry_after = max(0.1, self._window_seconds - (now - bucket[0]))
                return False, round(retry_after, 2)

            bucket.append(now)
            return True, 0.0

    def reset(self) -> None:
        """Clear all recorded windows (useful in tests)."""
        with self._lock:
            self._events.clear()


chat_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
