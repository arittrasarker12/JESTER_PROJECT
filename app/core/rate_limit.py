import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by arbitrary string keys."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[datetime]] = defaultdict(deque)

    def check_and_record(
        self,
        key: str,
        *,
        max_requests: int,
        window_minutes: int,
        now: datetime,
    ) -> bool:
        """Return True if allowed (and record attempt), False if rate limit exceeded."""
        cutoff = now - timedelta(minutes=window_minutes)
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (used in tests)."""
        with self._lock:
            self._buckets.clear()


password_reset_rate_limiter = SlidingWindowRateLimiter()
