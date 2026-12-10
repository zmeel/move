"""Total ascent and descent of a route from its elevation profile.

Elevation data is noisy: summing every small rise would count noise as climbing. Move uses
a hysteresis threshold of 5 m: while climbing, every new high counts; a drop only counts
(and turns the direction) once it is at least 5 m below the last high, and the other way
round while descending. Planned routes get their elevation from a terrain model, which is
smooth, so the threshold mostly removes rounding steps and short wiggles.
"""

from dataclasses import dataclass

ELEVATION_THRESHOLD_M = 5.0
UP = 1
DOWN = -1


@dataclass(frozen=True)
class ElevationChange:
    """Total climbing and descending in metres."""

    ascent_m: float
    descent_m: float


@dataclass
class HysteresisCounter:
    """The running state: last turning point or extreme, direction and totals."""

    reference_m: float
    direction: int = 0
    ascent_m: float = 0.0
    descent_m: float = 0.0

    def add(self, elevation_m: float) -> None:
        """Count a further rise or fall in the current direction, or a reversal of >= 5 m."""
        change_m = elevation_m - self.reference_m
        continues = change_m * self.direction > 0
        reverses = abs(change_m) >= ELEVATION_THRESHOLD_M and not continues
        if not (continues or reverses):
            return
        if change_m > 0:
            self.ascent_m += change_m
        else:
            self.descent_m -= change_m
        self.direction = UP if change_m > 0 else DOWN
        self.reference_m = elevation_m


def elevation_change(elevations_m: list[float]) -> ElevationChange | None:
    """Ascent and descent with a 5 m hysteresis; None with fewer than two elevations."""
    if len(elevations_m) < 2:
        return None
    counter = HysteresisCounter(elevations_m[0])
    for elevation_m in elevations_m[1:]:
        counter.add(elevation_m)
    return ElevationChange(counter.ascent_m, counter.descent_m)
