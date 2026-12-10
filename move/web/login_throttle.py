"""Slow down password guessing: after too many failed logins from one address, wait a while.

Kept in memory: the app runs as one process, and a restart may reset the count. Behind a
reverse proxy all requests come from the proxy's address, unless uvicorn trusts its
X-Forwarded-For header (--proxy-headers with --forwarded-allow-ips).
"""

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MAX_FAILURES = 10
WINDOW_S = 15 * 60


class LoginThrottle:
    """Counts failed logins per client address within a sliding window."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.failures: dict[str, deque[float]] = {}
        self.lock = Lock()

    def recent_failures(self, address: str) -> deque[float]:
        """The failures of an address within the window (older ones are dropped)."""
        moments = self.failures.setdefault(address, deque())
        while moments and moments[0] <= self.clock() - WINDOW_S:
            moments.popleft()
        return moments

    def is_blocked(self, address: str) -> bool:
        """Whether the address failed MAX_FAILURES times within the window."""
        with self.lock:
            return len(self.recent_failures(address)) >= MAX_FAILURES

    def record_failure(self, address: str) -> None:
        """Remember a failed login."""
        with self.lock:
            self.recent_failures(address).append(self.clock())

    def forget(self, address: str) -> None:
        """A successful login clears the count of the address."""
        with self.lock:
            self.failures.pop(address, None)


login_throttle = LoginThrottle()
