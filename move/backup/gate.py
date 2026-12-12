"""Pause the worker's sync and metrics jobs while a back-up is restored.

Jobs pass the gate one by one; maintenance closes it, waits until the running jobs are done,
and opens it again afterwards. Jobs that find the gate closed are skipped, not queued.
"""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager


class MaintenanceTimeoutError(RuntimeError):
    """Running jobs did not finish in time; the gate is open again."""


class MaintenanceGate:
    """Lets jobs run together, but never at the same time as maintenance."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._running_jobs = 0
        self._in_maintenance = False

    def try_enter(self) -> bool:
        """Register a starting job; False when maintenance is waiting or running."""
        with self._condition:
            if self._in_maintenance:
                return False
            self._running_jobs += 1
            return True

    def leave(self) -> None:
        """Register that a job has finished."""
        with self._condition:
            self._running_jobs -= 1
            self._condition.notify_all()

    def maintenance_waiting(self) -> bool:
        """Whether maintenance waits for the running jobs: a long job stops at a good moment."""
        with self._condition:
            return self._in_maintenance

    @contextmanager
    def maintenance(self, timeout_s: float | None = None) -> Iterator[None]:
        """Close the gate, wait for running jobs to finish, and reopen it afterwards.

        Raises MaintenanceTimeoutError when the jobs are still running after timeout_s.
        """
        with self._condition:
            self._in_maintenance = True
            if not self._condition.wait_for(lambda: self._running_jobs == 0, timeout_s):
                self._in_maintenance = False
                raise MaintenanceTimeoutError
        try:
            yield
        finally:
            with self._condition:
                self._in_maintenance = False

    def guarded(self, job: Callable[[], None]) -> Callable[[], None]:
        """The job, run only when the gate is open."""

        def run_when_open() -> None:
            if not self.try_enter():
                return
            try:
                job()
            finally:
                self.leave()

        run_when_open.__name__ = job.__name__
        return run_when_open
