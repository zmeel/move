"""JSON for the planning overview map: one coloured line per day of every visible plan."""

import json

from fastapi import APIRouter, Depends

from move.db.queries.plan_overview import overview_lines
from move.web.dependencies import DatabaseSession
from move.web.plans_overview import plan_cards
from move.web.viewer import CurrentViewer, current_viewer

# About 20 m: whole tours on one map need far fewer points than a single plan.
OVERVIEW_TOLERANCE_DEG = 0.0002

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])


def lines_by_plan(rows: list[tuple[int, str]]) -> dict[int, list[list[list[float]]]]:
    """Per plan the lines of its days, as [lat, lon] pairs for Leaflet."""
    lines: dict[int, list] = {}
    for plan_id, geojson in rows:
        coordinates = json.loads(geojson)["coordinates"]
        lines.setdefault(plan_id, []).append([[lat, lon] for lon, lat in coordinates])
    return lines


@router.get("/overview")
def plans_overview(session: DatabaseSession, viewer: CurrentViewer) -> dict:
    """Every plan the viewer may see, with its colour, size and routes."""
    cards = plan_cards(session, viewer)
    rows = overview_lines(session, [card.plan.id for card in cards], OVERVIEW_TOLERANCE_DEG)
    lines = lines_by_plan(rows)
    plans = [
        {
            "id": card.plan.id,
            "name": card.plan.name,
            "color": card.color,
            "size": card.size_text,
            "url": f"/plans/{card.plan.id}",
            "lines": lines.get(card.plan.id, []),
        }
        for card in cards
    ]
    return {"plans": plans}
