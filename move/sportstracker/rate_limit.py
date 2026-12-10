"""Keep a minimum time between requests, so Move stays within the API's rate limit.

All clients of one process share one limiter (shared_rate_limiter): the limit belongs to Move
as a whole, not to one account, so switching accounts or checking a new key must not reset it.
"""

import threading
import time
from collections.abc import Callable


class RateLimiter:
    """Blocks before each request until at least 1 / requests_per_second has passed."""

    def __init__(
        self,
        requests_per_second: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")
        self._min_interval_s = 1.0 / requests_per_second
        self._clock = clock
        self._sleep = sleep
        self._last_request_at: float | None = None
        self._lock = threading.Lock()

    def wait(self) -> None:
        """Sleep as long as needed before the next request may go out (thread-safe)."""
        with self._lock:
            self._wait_for_turn()

    def _wait_for_turn(self) -> None:
        """Sleep until the minimum interval since the previous request has passed."""
        now = self._clock()
        if self._last_request_at is not None:
            remaining_s = self._last_request_at + self._min_interval_s - now
            if remaining_s > 0:
                self._sleep(remaining_s)
                now += remaining_s
        self._last_request_at = now


_shared_limiters: dict[float, RateLimiter] = {}
_shared_limiters_lock = threading.Lock()


def shared_rate_limiter(requests_per_second: float) -> RateLimiter:
    """The one limiter of this process for this rate, shared by every client."""
    with _shared_limiters_lock:
        if requests_per_second not in _shared_limiters:
            _shared_limiters[requests_per_second] = RateLimiter(requests_per_second)
        return _shared_limiters[requests_per_second]
