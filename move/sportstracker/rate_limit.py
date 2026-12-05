"""Keep a minimum time between requests, so Move stays within the API's rate limit."""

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

    def wait(self) -> None:
        """Sleep as long as needed before the next request may go out."""
        now = self._clock()
        if self._last_request_at is not None:
            remaining_s = self._last_request_at + self._min_interval_s - now
            if remaining_s > 0:
                self._sleep(remaining_s)
                now += remaining_s
        self._last_request_at = now
