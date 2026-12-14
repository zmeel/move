"""JSON for the archive of a plan: its archived routes as lines, with the plan's days as a thin
backdrop. The archive page draws them; the day page and the route editor can show them too.
"""

from fastapi import APIRouter, Depends

from move.db.queries.plan_archive import archive_lines, archive_rows
from move.web.api.plans import BACKDROP_TOLERANCE_DEG, lat_lon_pairs, other_day_features
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.plan_archive_page import REASON_LABELS
from move.web.viewer import current_viewer

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])
ALL_DAYS = 0  # no day has this id: every day is the backdrop


@router.get("/{plan_id}/archive/map")
def archive_map(session: DatabaseSession, plan: VisiblePlan) -> dict:
    """The archived routes as [lat, lon] lines with name and reason, and the days thin."""
    lines = dict(archive_lines(session, plan.id, BACKDROP_TOLERANCE_DEG))
    archived = [
        {"id": row.id, "name": row.name, "reason": row.reason,
         "reason_label": REASON_LABELS[row.reason], "coordinates": lat_lon_pairs(lines[row.id])}
        for row in archive_rows(session, plan.id)
    ]  # fmt: skip
    return {"days": other_day_features(session, plan.id, ALL_DAYS), "archived": archived}
