"""Turn an inspiration route of a collection around, with the climbing of the other way."""

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.models import InspirationRoute
from move.db.queries.inspiration_turn import part_elevations, turn_route


def climbing_m(elevations_per_part: list[list[float]]) -> float | None:
    """The climbing of all parts together; a gap between parts is no climbing. None when no
    part has elevations."""
    changes = [elevation_change(elevations_m) for elevations_m in elevations_per_part]
    ascents_m = [change.ascent_m for change in changes if change]
    return sum(ascents_m) if ascents_m else None


def turn_inspiration(session: Session, route: InspirationRoute) -> None:
    """The end becomes the start. The climbing is counted anew: what went down now goes up."""
    turn_route(session, route.id)
    if route.has_elevation:
        route.ascent_m = climbing_m(part_elevations(session, route.id))
