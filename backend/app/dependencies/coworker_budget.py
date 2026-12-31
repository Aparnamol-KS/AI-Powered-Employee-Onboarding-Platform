from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Depends, HTTPException

from backend.app.dependencies.auth import get_current_user
from backend.app.models import User


class CoworkerRateLimiter:
    """Thread-safe rolling request quota for this server process."""

    def __init__(self, limit: int = 10, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: deque[tuple[float, int]] = deque()
        self._by_user: dict[int, deque[float]] = {}
        self._lock = Lock()

    def check(self, user_id: int) -> None:
        with self._lock:
            now = monotonic()
            while self._events and self._events[0][0] <= now - self.window_seconds:
                _, expired_user_id = self._events.popleft()
                timestamps = self._by_user[expired_user_id]
                timestamps.popleft()
                if not timestamps:
                    del self._by_user[expired_user_id]

            timestamps = self._by_user.setdefault(user_id, deque())
            if len(timestamps) >= self.limit:
                retry_after = ceil(timestamps[0] + self.window_seconds - now)
                raise HTTPException(
                    status_code=429,
                    detail="Too many AI assistant requests. Try again shortly.",
                    headers={"Retry-After": str(max(1, retry_after))},
                )

            timestamps.append(now)
            self._events.append((now, user_id))


rate_limiter = CoworkerRateLimiter()


def require_coworker_budget(user: User = Depends(get_current_user)) -> None:
    rate_limiter.check(user.id)
