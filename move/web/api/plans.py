"""JSON for the map of a plan: the route of every day and the waypoints."""

import json

from fastapi import APIRouter, Depends

from move.db.queries.plan_days import day_lines, day_rows
from move.db.queries.plan_waypoints import waypoint_rows
from move.planning.categories import CATEGORY_LABELS, CATEGORY_SYMBOLS
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.plan_page import day_views
from move.web.viewer import current_viewer

# About 1 m: removes points on straight stretches without changing how the route looks.
SIMPLIFY_TOLERANCE_DEG = 0.00001

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])


def lat_lon_pairs(geojson: str) -> list[list[float]]:
    """The coordinates of a GeoJSON line as [lat, lon] pairs (without elevation), for Leaflet."""
    return [[lat, lon] for lon, lat, *_elevation in json.loads(geojson)["coordinates"]]


def day_features(session: DatabaseSession, plan_id: int) -> list[dict]:
    """Every day with its number, name, colour and simplified line."""
    lines = dict(day_lines(session, plan_id, SIMPLIFY_TOLERANCE_DEG))
    return [
        {
            "id": view.day.id,
            "number": view.number,
            "name": view.day.name,
            "color": view.color,
            "distance": view.distance_text,
            "coordinates": lat_lon_pairs(lines[view.day.id]),
        }
        for view in day_views(day_rows(session, plan_id))
    ]


@router.get("/{plan_id}/map")
def plan_map(session: DatabaseSession, plan: VisiblePlan) -> dict:
    """Days and waypoints of a plan the viewer may see."""
    waypoints = [
        {
            "id": row.id,
            "lat": row.lat,
            "lon": row.lon,
            "name": row.name,
            "note": row.note,
            "label": CATEGORY_LABELS[row.category],
            "symbol": CATEGORY_SYMBOLS[row.category],
        }
        for row in waypoint_rows(session, plan.id)
    ]
    return {"days": day_features(session, plan.id), "waypoints": waypoints}
