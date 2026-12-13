"""Download a plan, or one day of it, as a GPX file: for a watch, a bike computer or another
app. Everyone who may see the plan may download it. A day's file has the waypoints near it.
The saved routes go in, not a concept still open in the route editor.
"""

import re
import unicodedata
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from move.db.queries.plan_gpx import day_tracks, export_waypoints
from move.planning.gpx_export import gpx_document
from move.web.plan_access import DayOfPlan, OnPlan
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer)])
GPX_MEDIA_TYPE = "application/gpx+xml"
FALLBACK_FILE_NAME = "planning"
MAX_FILE_NAME_LENGTH = 80


def ascii_file_name(name: str) -> str:
    """A plain file name: 'Eifel – 2. Daun' -> 'Eifel-2-Daun'; accents lose their marks."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", plain)
    return "-".join(words)[:MAX_FILE_NAME_LENGTH] or FALLBACK_FILE_NAME


def readable_file_name(name: str) -> str:
    """The name without the characters a file name cannot have: 'Dag 1: Daun' -> 'Dag 1 Daun'."""
    allowed = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name)
    return " ".join(allowed.split())[:MAX_FILE_NAME_LENGTH].strip(" .") or FALLBACK_FILE_NAME


def gpx_download(content: bytes, name: str) -> Response:
    """The file as a download, named after the plan or day (UTF-8 for browsers that read it)."""
    readable = quote(readable_file_name(name) + ".gpx", safe="")
    plain = ascii_file_name(name)
    disposition = f"attachment; filename=\"{plain}.gpx\"; filename*=UTF-8''{readable}"
    return Response(content, media_type=GPX_MEDIA_TYPE,
                    headers={"Content-Disposition": disposition})  # fmt: skip


@router.get("/gpx")
def plan_gpx(on: OnPlan) -> Response:
    """The whole plan: every day as a track, and all its waypoints."""
    tracks = day_tracks(on.session, on.plan.id)
    waypoints = export_waypoints(on.session, on.plan.id)
    return gpx_download(gpx_document(on.plan.name, tracks, waypoints), on.plan.name)


@router.get("/days/{day_id}/gpx")
def day_gpx(on: OnPlan, day: DayOfPlan) -> Response:
    """One day as a track, with the plan's waypoints within 1 km of it."""
    [track] = day_tracks(on.session, on.plan.id, day.id)
    waypoints = export_waypoints(on.session, on.plan.id, near_day=day.id)
    name = f"{on.plan.name} - {track.name}"
    return gpx_download(gpx_document(name, [track], waypoints), name)
