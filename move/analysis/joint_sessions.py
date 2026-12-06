"""Find spinning sessions two people did together: workouts of different people that overlap.

Two workouts form a joint session when their overlap is at least half of the shorter one.
Each workout is in at most one session; the pairs with the largest overlap are chosen first.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_OVERLAP_SHARE = 0.5  # of the shorter workout


@dataclass(frozen=True)
class TimedWorkout:
    """A workout of a person (owner: user id, None for the admin) with its time span."""

    workout_id: int
    owner: int | None
    start_time: datetime
    duration_s: float

    @property
    def end_time(self) -> datetime:
        """Start plus duration."""
        return self.start_time + timedelta(seconds=self.duration_s)


def overlap_s(first: TimedWorkout, second: TimedWorkout) -> float:
    """Seconds both workouts were running: min(ends) − max(starts), at least 0."""
    start = max(first.start_time, second.start_time)
    end = min(first.end_time, second.end_time)
    return max((end - start).total_seconds(), 0.0)


def is_joint(first: TimedWorkout, second: TimedWorkout) -> bool:
    """Different people, and together for at least half of the shorter workout."""
    if first.owner == second.owner:
        return False
    shorter_s = min(first.duration_s, second.duration_s)
    return shorter_s > 0 and overlap_s(first, second) >= MIN_OVERLAP_SHARE * shorter_s


def overlapping_pairs(ordered: list[TimedWorkout]) -> Iterator[tuple[TimedWorkout, TimedWorkout]]:
    """Joint pairs among workouts sorted by start: later ones only until the first one ends."""
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            if second.start_time >= first.end_time:
                break
            if is_joint(first, second):
                yield first, second


def joint_sessions(workouts: list[TimedWorkout]) -> list[tuple[TimedWorkout, TimedWorkout]]:
    """Pairs of workouts done together, newest first; earlier start first within a pair."""
    ordered = sorted(workouts, key=lambda workout: workout.start_time)
    candidates = list(overlapping_pairs(ordered))
    candidates.sort(key=lambda pair: -overlap_s(*pair))
    used: set[int] = set()
    pairs = []
    for first, second in candidates:
        if first.workout_id not in used and second.workout_id not in used:
            used.update((first.workout_id, second.workout_id))
            pairs.append((first, second))
    return sorted(pairs, key=lambda pair: pair[0].start_time, reverse=True)
