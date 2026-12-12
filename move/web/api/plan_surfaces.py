"""JSON for the surface of a plan's routes: stretches per day as lines, with their distances.

Distances count from the start of the plan (or of the one day asked for), like the profile,
so the page can put the surface under the elevation profile.
"""

from fastapi import APIRouter, Depends

from move.config import get_settings
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_surface_rows import StretchRow, stretch_rows
from move.planning.surfaces import SURFACE_LABELS
from move.web.api.plans import SIMPLIFY_TOLERANCE_DEG, OneDay, lat_lon_pairs
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.plan_page import DayView, day_views
from move.web.viewer import current_viewer

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])


def stretch_feature(row: StretchRow, day_start_m: float) -> dict:
    """One stretch: its surface, where it lies in the plan in metres, and its line."""
    return {
        "surface": row.surface,
        "start_m": round(day_start_m + row.start_m),
        "end_m": round(day_start_m + row.start_m + row.length_m),
        "coordinates": lat_lon_pairs(row.line),
    }


def day_surface(view: DayView, rows: list[StretchRow], start_m: float) -> dict:
    """A day with its status ('pending', 'done' or 'failed') and its stretches."""
    return {
        "id": view.day.id,
        "number": view.number,
        "status": view.day.surface_status,
        "stretches": [stretch_feature(row, start_m) for row in rows],
    }


@router.get("/{plan_id}/surfaces")
def plan_surfaces(session: DatabaseSession, plan: VisiblePlan, day_id: OneDay = None) -> dict:
    """The surface of every day of the plan, or of one day; and the names of the surfaces."""
    views = [
        view for view in day_views(day_rows(session, plan.id)) if day_id in (None, view.day.id)
    ]
    rows_by_day: dict[int, list[StretchRow]] = {}
    for row in stretch_rows(session, plan.id, day_id, SIMPLIFY_TOLERANCE_DEG):
        rows_by_day.setdefault(row.day_id, []).append(row)
    days, start_m = [], 0.0
    for view in views:
        days.append(day_surface(view, rows_by_day.get(view.day.id, []), start_m))
        start_m += view.day.distance_m
    return {"labels": SURFACE_LABELS, "lookup": get_settings().surface_lookup, "days": days}
