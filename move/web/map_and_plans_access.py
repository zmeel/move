"""What a user who sees only the map and the plans may open.

The allowed paths are listed here, so a page added later stays closed to such a user until it
is put on the list. The start page (/) is the dashboard with analyses; they go to the plans.
"""

from fastapi import HTTPException

HTTP_FORBIDDEN = 403
START_PATH = "/"
PLANS_PATH = "/plans"
MAP_AND_PLANS_PATHS = (
    "/map",
    "/api/map/",
    PLANS_PATH,
    "/api/plans/",
    "/notes/preview",  # the preview of the notes of a plan day
    "/password",
)
ONLY_MAP_AND_PLANS = "Je ziet alleen de kaart en de planning."


class MapAndPlansStartError(Exception):
    """The start page of a user who sees only the map and the plans is the list of plans."""


def check_map_and_plans_path(path: str) -> None:
    """Refuse every page but the map and the plans; the start page sends them to the plans."""
    if path == START_PATH:
        raise MapAndPlansStartError
    if not path.startswith(MAP_AND_PLANS_PATHS):
        raise HTTPException(HTTP_FORBIDDEN, ONLY_MAP_AND_PLANS)
