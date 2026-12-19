"""Slow down password guessing: limit the login attempts per address and per username.

An attempt is counted before the password is checked (reserved), so parallel requests cannot
all slip through before the first failure is counted. A successful login clears the count of
its address and username. The username limit also holds when an attacker spreads the attempts
over many addresses; the price is that someone can lock an account for a while by guessing.

Kept in memory: the app runs as one process, and a restart may reset the count. Behind a
reverse proxy all requests come from the proxy's address, unless uvicorn trusts its
X-Forwarded-For header (--proxy-headers with --forwarded-allow-ips).
"""

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MAX_ATTEMPTS_PER_ADDRESS = 10
MAX_ATTEMPTS_PER_USERNAME = 5
WINDOW_S = 15 * 60


def username_key(username: str) -> str:
    """Count 'Jan', 'jan ' and 'JAN' as one username."""
    return username.strip().casefold()


class AttemptCounter:
    """Attempts per key within a sliding window, up to a limit. Not thread-safe on its own."""

    def __init__(self, limit: int, clock: Callable[[], float]) -> None:
        self.limit = limit
        self.clock = clock
        self.attempts: dict[str, deque[float]] = {}

    def recent(self, key: str) -> deque[float]:
        """The attempts of a key within the window (older ones are dropped)."""
        moments = self.attempts.setdefault(key, deque())
        while moments and moments[0] <= self.clock() - WINDOW_S:
            moments.popleft()
        return moments

    def is_full(self, key: str) -> bool:
        """Whether the key reached its limit within the window."""
        return len(self.recent(key)) >= self.limit

    def add(self, key: str) -> None:
        """Count one attempt."""
        self.recent(key).append(self.clock())

    def forget(self, key: str) -> None:
        """Clear the count of a key."""
        self.attempts.pop(key, None)

    def sweep(self) -> None:
        """Drop the keys without attempts in the window, so random usernames do not pile up."""
        for key in list(self.attempts):
            if not self.recent(key):
                del self.attempts[key]


class LoginThrottle:
    """Counts login attempts per client address and per username."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.by_address = AttemptCounter(MAX_ATTEMPTS_PER_ADDRESS, clock)
        self.by_username = AttemptCounter(MAX_ATTEMPTS_PER_USERNAME, clock)
        self.lock = Lock()

    def reserve(self, address: str, username: str) -> bool:
        """Count an attempt before it is checked; False, and nothing counted, when blocked."""
        name = username_key(username)
        with self.lock:
            self.by_address.sweep()
            self.by_username.sweep()
            if self.by_address.is_full(address) or self.by_username.is_full(name):
                return False
            self.by_address.add(address)
            self.by_username.add(name)
            return True

    def forget(self, address: str, username: str) -> None:
        """A successful login clears the count of its address and username."""
        with self.lock:
            self.by_address.forget(address)
            self.by_username.forget(username_key(username))


login_throttle = LoginThrottle()
