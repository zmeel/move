"""Split a day of a plan where someone clicked on its route, or join it with the next day.

Each part gets its own distance and, when the route has real elevations, its own climbing. The
routes from before, and the alternatives of the days, go to the plan's archive first.
"""

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.models import PlanDay
from move.db.queries.plan_day_edits import (
    days_in_order,
    joined_route,
    locate_on_route,
    lock_day,
    lock_next_day,
    make_room_after,
    route_elevations,
    route_part,
)
from move.db.queries.plan_day_workouts import move_links
from move.db.queries.plan_link_parts import split_links
from move.db.queries.plan_surface_edits import flat_lengths, join_surfaces, split_surfaces
from move.db.queries.route_versions import forget_versions
from move.planning.leg_edits import join_legs, split_legs
from move.planning.part_names import as_part, renumbered
from move.planning.route_archive import Archiving, archive_whole_day

MIN_PART_M = 100.0
MAX_CLICK_DISTANCE_M = 500.0


class DayEditError(ValueError):
    """The split or join is not possible; the message says why, in Dutch."""


def update_climbing(session: Session, day: PlanDay) -> None:
    """Calculate ascent and descent again from the route's elevations, if it has them."""
    session.flush()
    change = elevation_change(route_elevations(session, day.id)) if day.has_elevation else None
    day.ascent_m = change.ascent_m if change else None
    day.descent_m = change.descent_m if change else None


def renumber_parts(session: Session, plan_id: int) -> None:
    """Number the parts of split routes again, in the order of the days."""
    days = days_in_order(session, plan_id)
    names = renumbered([day.name for day in days], [day.source_file for day in days])
    for day, name in zip(days, names, strict=True):
        day.name = name


def split_fraction(session: Session, day: PlanDay, lat: float, lon: float) -> float:
    """Where along the route to split; refuses clicks far from it or near either end."""
    position = locate_on_route(session, day.id, lat, lon)
    if position.distance_from_route_m > MAX_CLICK_DISTANCE_M:
        raise DayEditError("Klik op de route om hem te splitsen.")
    first_part_m = position.fraction * position.route_length_m
    if min(first_part_m, position.route_length_m - first_part_m) < MIN_PART_M:
        raise DayEditError("Splits minstens 100 m van het begin of het eind van de route.")
    return position.fraction


def split_along(session: Session, day: PlanDay, second: PlanDay, fraction: float) -> None:
    """The links, surface and legs of a day split at the fraction, over both parts."""
    split_links(session, day.id, second.id)
    split_surfaces(session, day, second, fraction)
    split_legs(session, day.id, second.id, fraction)


def second_part(session: Session, day: PlanDay, route: object) -> PlanDay:
    """The new day right after this one, with the second part of its route."""
    make_room_after(session, day)
    second = PlanDay(plan_id=day.plan_id, position=day.position + 1, name=as_part(day.name))
    second.source_file, second.has_elevation = day.source_file, day.has_elevation
    second.route_owner_id, second.route = day.route_owner_id, route
    return second


def split_day(
    session: Session, day: PlanDay, place: tuple[float, float], archiving: Archiving
) -> PlanDay:
    """Cut the day in two at the clicked (lat, lon); the second part becomes the next day.

    Notes stay; links, surface and legs follow the route; earlier versions are forgotten."""
    lock_day(session, day)
    fraction = split_fraction(session, day, *place)
    archive_whole_day(session, day, archiving)
    first_route = route_part(session, day.id, 0.0, fraction)
    second_route = route_part(session, day.id, fraction, 1.0)
    second = second_part(session, day, second_route)
    day.route, day.name = first_route, as_part(day.name)
    forget_versions(session, day.id)
    session.add(second)
    for part in (day, second):
        update_climbing(session, part)
    split_along(session, day, second, fraction)
    renumber_parts(session, day.plan_id)
    return second


def join_notes(day: PlanDay, second: PlanDay) -> None:
    """Keep the notes of both days, the second below the first; a new version for editors."""
    if not second.notes.strip():
        return
    day.notes = f"{day.notes.rstrip()}\n\n{second.notes}" if day.notes.strip() else second.notes
    day.notes_version += 1


def join_routes(session: Session, day: PlanDay, second: PlanDay) -> None:
    """The second day's route, surface and legs after the first day's; its versions go."""
    lengths = flat_lengths(session, day.id, second.id)
    day.route = joined_route(session, day.id, second.id)
    forget_versions(session, day.id)  # the second day's go with it
    join_surfaces(session, day, second, (lengths[day.id], lengths[second.id]))
    join_legs(session, day.id, second.id, (lengths[day.id], lengths[second.id]))
    day.has_elevation = day.has_elevation and second.has_elevation


def join_with_next(session: Session, day: PlanDay, archiving: Archiving) -> None:
    """Glue the next day to the end of this one and remove it; its notes come along."""
    second = lock_next_day(session, day)
    if second is None:
        raise DayEditError("Dit is de laatste dag: er is niets om mee samen te voegen.")
    for part in (day, second):
        archive_whole_day(session, part, archiving)
    join_notes(day, second)
    climbs = (day.ascent_m, second.ascent_m, day.descent_m, second.descent_m)
    join_routes(session, day, second)
    move_links(session, second.id, day.id)
    session.delete(second)
    update_climbing(session, day)
    if not day.has_elevation and None not in climbs:  # older days: add up what is known
        day.ascent_m, day.descent_m = climbs[0] + climbs[1], climbs[2] + climbs[3]
    renumber_parts(session, day.plan_id)
