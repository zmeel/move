"""Inspiration routes as lines: the viewer's own collection for its page, and those a plan shows
for the maps of the plan (plan_inspiration.js).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries.inspiration import (
    own_inspiration_lines,
    own_inspirations,
    plan_inspiration_lines,
)
from move.web.api.geojson_lines import lat_lon_pairs
from move.web.dependencies import DatabaseSession
from move.web.viewer import CurrentViewer, current_viewer

INSPIRATION_TOLERANCE_DEG = 0.0001  # about 10 m: a wide band to look at, not to edit

router = APIRouter(
    prefix="/api/plans/inspiration", tags=["plans"], dependencies=[Depends(current_viewer)]
)


def plan_inspiration_features(session: Session, plan_id: int) -> list[dict]:
    """The inspiration routes the plan shows, with name and owner."""
    admin = get_settings().admin_username
    return [
        {"id": own_id, "name": name, "owner": owner or admin, "coordinates": lat_lon_pairs(line)}
        for own_id, name, owner, line in plan_inspiration_lines(
            session, plan_id, INSPIRATION_TOLERANCE_DEG
        )
    ]


@router.get("/map")
def inspiration_map(session: DatabaseSession, viewer: CurrentViewer) -> dict:
    """The viewer's own collection as [lat, lon] lines."""
    lines = dict(own_inspiration_lines(session, viewer.user_id, INSPIRATION_TOLERANCE_DEG))
    routes = [
        {"id": row.id, "name": row.name, "coordinates": lat_lon_pairs(lines[row.id])}
        for row in own_inspirations(session, viewer.user_id)
    ]
    return {"routes": routes}
