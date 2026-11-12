import time
from collections import defaultdict, deque


class LoginRateLimiter:
    """Failed-login limiter keyed by username and by client IP.

    In-memory is enough: one API process, a handful of users.
    """

    def __init__(self, max_failures: int, window_s: int):
        self.max_failures = max_failures
        self.window_s = window_s
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        while q and now - q[0] > self.window_s:
            q.popleft()
        return q

    def retry_after(self, *keys: str) -> int:
        """Seconds until a login attempt is allowed again (0 = allowed)."""
        now = time.monotonic()
        wait = 0.0
        for key in keys:
            q = self._prune(key, now)
            if len(q) >= self.max_failures:
                wait = max(wait, self.window_s - (now - q[0]))
        return int(wait) + (1 if wait else 0)

    def failure(self, *keys: str) -> None:
        now = time.monotonic()
        for key in keys:
            self._failures[key].append(now)

    def success(self, *keys: str) -> None:
        for key in keys:
            self._failures.pop(key, None)
