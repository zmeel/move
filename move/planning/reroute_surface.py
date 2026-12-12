"""The surface of a day after a stretch of its route was replaced (Route wijzigen), or after
the route was turned around.

The parts before and after the stretch keep their surface: their stretches are moved to where
those parts now lie on the longer or shorter route. The new stretch is 'unknown' until the
worker looks the day up again. A route turned around keeps every stretch, mirrored.
Fractions are of the flat route, as everywhere (surfaces.py).
"""

from dataclasses import dataclass

from move.planning.surfaces import UNKNOWN_CLASS, SurfaceStretch

MIN_STRETCH_FRACTION = 1e-9  # shorter is rounding, not a stretch


@dataclass(frozen=True)
class Section:
    """A part of a route between two fractions (0 = start, 1 = end)."""

    start: float
    end: float


def moved_part(stretch: SurfaceStretch, old: Section, new: Section) -> SurfaceStretch | None:
    """The part of the stretch within old, moved linearly onto new; None if nothing is left."""
    start, end = max(stretch.start_fraction, old.start), min(stretch.end_fraction, old.end)
    if end - start <= MIN_STRETCH_FRACTION or old.end - old.start <= MIN_STRETCH_FRACTION:
        return None
    scale = (new.end - new.start) / (old.end - old.start)
    return SurfaceStretch(
        new.start + (start - old.start) * scale,
        new.start + (end - old.start) * scale,
        stretch.surface,
        stretch.osm_surface,
    )


def rerouted_stretches(
    stretches: list[SurfaceStretch], replaced: Section, new_part: Section
) -> list[SurfaceStretch]:
    """The stretches on the changed route: replaced (old fractions) became new_part (new ones)."""
    before = [moved_part(stretch, Section(0.0, replaced.start), Section(0.0, new_part.start))
              for stretch in stretches]  # fmt: skip
    after = [moved_part(stretch, Section(replaced.end, 1.0), Section(new_part.end, 1.0))
             for stretch in stretches]  # fmt: skip
    middle = SurfaceStretch(new_part.start, new_part.end, UNKNOWN_CLASS, None)
    return [stretch for stretch in [*before, middle, *after] if stretch is not None]


def mirrored_stretches(stretches: list[SurfaceStretch]) -> list[SurfaceStretch]:
    """The stretches of the route turned around: a fraction f becomes 1 - f, in order again."""
    return [
        SurfaceStretch(1.0 - stretch.end_fraction, 1.0 - stretch.start_fraction,
                       stretch.surface, stretch.osm_surface)
        for stretch in reversed(stretches)
    ]  # fmt: skip
