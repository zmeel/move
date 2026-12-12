"""How long the worker leaves a busy Overpass server alone: longer after each busy answer.

The public server shares its time between everyone; when it says it is busy (or does not
answer), asking again soon only adds to the queue. Its Retry-After, when given, is respected.
"""

from dataclasses import dataclass

FIRST_WAIT_S = 240.0  # two runs of the worker
MAX_WAIT_S = 3600.0
MAX_DOUBLINGS = 4  # 240 s, 8, 16, 32 minutes, then an hour


@dataclass
class BusyBackoff:
    """Times in seconds of time.monotonic(): when the server may be asked again."""

    busy_answers: int = 0
    not_before_s: float = 0.0

    def may_ask(self, now_s: float) -> bool:
        """Whether the wait after the last busy answer is over."""
        return now_s >= self.not_before_s

    def busy(self, now_s: float, retry_after_s: float | None) -> float:
        """Note a busy answer; returns how long to wait, doubling each time up to an hour."""
        self.busy_answers += 1
        doubled_s = FIRST_WAIT_S * 2 ** min(self.busy_answers - 1, MAX_DOUBLINGS)
        wait_s = min(MAX_WAIT_S, max(doubled_s, retry_after_s or 0.0))
        self.not_before_s = now_s + wait_s
        return wait_s

    def calm(self) -> None:
        """A run without busy answers: the next busy answer waits the shortest time again."""
        self.busy_answers = 0
