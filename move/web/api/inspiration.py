"""Inspiration routes as lines: the viewer's own collection for its page, with the elevation
profile of one, and those a plan shows for the maps of the plan (plan_inspiration.js).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries.inspiration import (
    InspirationRow,
    own_inspiration_lines,
    own_inspirations,
    plan_inspiration_lines,
)
from move.db.queries.inspiration_profile import inspiration_length_m, inspiration_profile_points
from move.web.api.elevation_profile import one_route_profile
from move.web.api.geojson_lines import lat_lon_lines
from move.web.dependencies import DatabaseSession
from move.web.formatting import route_numbers_text, stages_text
from move.web.inspiration_access import OwnInspiration
from move.web.viewer import CurrentViewer, current_viewer

INSPIRATION_TOLERANCE_DEG = 0.00005  # about 5 m: near enough for Street View on the road
PROFILE_COLOR = "#8a6d00"  # a darker yellow than the band: it shows as a line on white

router = APIRouter(
    prefix="/api/plans/inspiration", tags=["plans"], dependencies=[Depends(current_viewer)]
)


def inspiration_numbers(row: InspirationRow) -> str:
    """'2340,0 km · ↑ 900 m · 114 etappes', without what does not apply."""
    return route_numbers_text(row.distance_m, row.ascent_m) + stages_text(row.part_count)


def plan_inspiration_features(session: Session, plan_id: int) -> list[dict]:
    """The inspiration routes the plan shows, with name and owner."""
    admin = get_settings().admin_username
    return [
        {"id": own_id, "name": name, "owner": owner or admin, "coordinates": lat_lon_lines(line)}
        for own_id, name, owner, line in plan_inspiration_lines(
            session, plan_id, INSPIRATION_TOLERANCE_DEG
        )
    ]


def turned_answer(session: Session, owner_id: int | None, inspiration_id: int) -> dict:
    """What the page draws anew after turning a route around: its lines and its numbers."""
    (row,) = own_inspirations(session, owner_id, inspiration_id)
    lines = own_inspiration_lines(session, owner_id, INSPIRATION_TOLERANCE_DEG, inspiration_id)
    return {"coordinates": lat_lon_lines(lines[0][1]), "numbers": inspiration_numbers(row)}


@router.get("/map")
def inspiration_map(session: DatabaseSession, viewer: CurrentViewer) -> dict:
    """The viewer's own collection, each route as one or more [lat, lon] lines (its parts)."""
    lines = dict(own_inspiration_lines(session, viewer.user_id, INSPIRATION_TOLERANCE_DEG))
    routes = [
        {"id": row.id, "name": row.name, "coordinates": lat_lon_lines(lines[row.id])}
        for row in own_inspirations(session, viewer.user_id)
    ]
    return {"routes": routes}


@router.get("/{inspiration_id}/profile")
def inspiration_profile(session: DatabaseSession, route: OwnInspiration) -> dict:
    """The elevation profile of one route, its parts one after the other (no points without real
    elevations)."""
    points = inspiration_profile_points(session, route.id) if route.has_elevation else []
    about = {"id": route.id, "name": route.name, "color": PROFILE_COLOR}
    return one_route_profile(about, points, inspiration_length_m(session, route.id))
