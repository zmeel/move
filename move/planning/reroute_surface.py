"""The surface of a route after a stretch of it was replaced, it was made longer or shorter, or
it was turned around (the route editor).

The parts before and after the stretch keep their surface: their stretches are moved to where
those parts now lie on the longer or shorter route. The new stretch gets the surface of the
roads BRouter follows (route_surface.py), or 'unknown' without them. A route turned around
keeps every stretch, mirrored. Fractions are of the flat route, as everywhere (surfaces.py).
The legs of a route (legs.py) are parts between fractions too, and move along the same way.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Protocol

from move.planning.surfaces import UNKNOWN_CLASS, SurfaceStretch, surface_shares

MIN_STRETCH_FRACTION = 1e-9  # shorter is rounding, not a stretch


class Stretch(Protocol):
    """A part of a route between two fractions, with something of its own (surface, leg)."""

    start_fraction: float
    end_fraction: float


@dataclass(frozen=True)
class Section:
    """A part of a route between two fractions (0 = start, 1 = end)."""

    start: float
    end: float


def moved_part[S: Stretch](stretch: S, old: Section, new: Section) -> S | None:
    """The part of the stretch within old, moved linearly onto new; None if nothing is left."""
    start, end = max(stretch.start_fraction, old.start), min(stretch.end_fraction, old.end)
    if end - start <= MIN_STRETCH_FRACTION or old.end - old.start <= MIN_STRETCH_FRACTION:
        return None
    scale = (new.end - new.start) / (old.end - old.start)
    return replace(
        stretch,
        start_fraction=new.start + (start - old.start) * scale,
        end_fraction=new.start + (end - old.start) * scale,
    )


def placed_part(new_part: Section, part_surface: list[SurfaceStretch]) -> list:
    """The new part's own stretches (fractions of the part) placed onto it; unknown without."""
    if not part_surface:
        return [SurfaceStretch(new_part.start, new_part.end, UNKNOWN_CLASS, None)]
    return [moved_part(stretch, Section(0.0, 1.0), new_part) for stretch in part_surface]


def spliced[S: Stretch](stretches: list[S], replaced: Section, new_part: Section, middle: list):
    """The stretches around replaced (old fractions) moved around new_part (new fractions),
    with the middle stretches in between; empty ones left out."""
    before = [moved_part(stretch, Section(0.0, replaced.start), Section(0.0, new_part.start))
              for stretch in stretches]  # fmt: skip
    after = [moved_part(stretch, Section(replaced.end, 1.0), Section(new_part.end, 1.0))
             for stretch in stretches]  # fmt: skip
    return [stretch for stretch in [*before, *middle, *after] if stretch is not None]


def rerouted_stretches(
    stretches: list[SurfaceStretch],
    replaced: Section,
    new_part: Section,
    part_surface: list[SurfaceStretch],
) -> list[SurfaceStretch]:
    """The stretches on the changed route: replaced (old fractions) became new_part (new ones)."""
    return spliced(stretches, replaced, new_part, placed_part(new_part, part_surface))


def new_section(replaced: Section, flat_lengths: tuple[float, float]) -> Section:
    """Where the new part lies on the changed route: the parts around it keep their length, so
    their fractions scale by the flat lengths of the route before and after (old / new)."""
    old_length, new_length = flat_lengths
    scale = old_length / (new_length or 1.0)
    return Section(replaced.start * scale, 1.0 - (1.0 - replaced.end) * scale)


def section_shares(stretches: list[SurfaceStretch], section: Section) -> list[tuple[str, int]]:
    """(label, whole percent) per surface of the stored stretches within a section of the route."""
    totals: dict[str, float] = defaultdict(float)
    for stretch in stretches:
        part = moved_part(stretch, section, section)
        if part is not None:
            totals[part.surface] += part.end_fraction - part.start_fraction
    return surface_shares(totals)


def mirrored_stretches[S: Stretch](stretches: list[S]) -> list[S]:
    """The stretches of the route turned around: a fraction f becomes 1 - f, in order again."""
    return [
        replace(stretch, start_fraction=1.0 - stretch.end_fraction,
                end_fraction=1.0 - stretch.start_fraction)
        for stretch in reversed(stretches)
    ]  # fmt: skip


def followed_surface(
    stretches: list[SurfaceStretch] | None,
    replaced: Section,
    flat_lengths: tuple[float, float],
    part_surface: list[SurfaceStretch] | None,
) -> list[SurfaceStretch] | None:
    """The surface after replaced (old fractions) got a new part; None if not known.

    flat_lengths are the flat lengths of the route before and after (new_section). Without a
    surface of the route, or of the new part, the surface is not known."""
    if stretches is None or part_surface is None:
        return None
    new_part = new_section(replaced, flat_lengths)
    return rerouted_stretches(stretches, replaced, new_part, part_surface)


def kept_stretches[S: Stretch](stretches: list[S] | None, kept: Section) -> list[S] | None:
    """The surface of the route cut back to the part kept, whose fractions run 0 to 1 again."""
    if stretches is None:
        return None
    moved = [moved_part(stretch, kept, Section(0.0, 1.0)) for stretch in stretches]
    return [stretch for stretch in moved if stretch is not None]
