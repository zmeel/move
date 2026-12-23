"""Add uploaded GPX files to a plan: every track becomes a day, every waypoint a waypoint.

Files are handled in natural name order ('dag 2' before 'dag 10'), so separate days
uploaded together end up in the right order. A file Move cannot read is skipped with a
message; the other files are still added.
"""

import re
from dataclasses import dataclass, field
from pathlib import PurePath

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.queries.plan_days import NewDay, add_day
from move.db.queries.plan_waypoints import add_waypoint, has_waypoint_near
from move.planning.categories import category_from_symbol
from move.planning.gpx import GpxError, GpxTrack, GpxWaypoint, ParsedGpx, parse_gpx
from move.planning.route_points import filled_elevations

MAX_GPX_BYTES = 20 * 1024 * 1024
MAX_FILE_NAME_LENGTH = 255
DIGITS = re.compile(r"(\d+)")


@dataclass
class ImportResult:
    """How many days and waypoints were added, and a message per refused file."""

    days: int = 0
    waypoints: int = 0
    errors: list[str] = field(default_factory=list)


def natural_key(file_name: str) -> list[object]:
    """Sort key that compares numbers by value: 'dag 2' < 'dag 10'."""
    parts = DIGITS.split(file_name.lower())
    return [int(part) if part.isdecimal() else part for part in parts]


def new_day(track: GpxTrack, file_name: str) -> NewDay:
    """A track as a day, with an elevation per point and its climbing."""
    elevations_m = filled_elevations([point.elevation_m for point in track.points])
    climbing = elevation_change(elevations_m) if elevations_m else None
    return NewDay(track.name, file_name, track.points, elevations_m, climbing)


def add_gpx_waypoint(session: Session, plan_id: int, waypoint: GpxWaypoint, author: str) -> bool:
    """Add a GPX waypoint unless the plan has one with the same name at the same place."""
    point = waypoint.point
    if has_waypoint_near(session, plan_id, waypoint.name, point.lat, point.lon):
        return False
    values = {"category": category_from_symbol(waypoint.symbol), "name": waypoint.name}
    values |= {"note": waypoint.description, "lat": point.lat, "lon": point.lon}
    add_waypoint(session, plan_id, values, author)
    return True


def in_name_order(uploads: list[tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """The uploads in natural name order, each with a file name that fits the database."""
    ordered = sorted(uploads, key=lambda upload: natural_key(upload[0]))
    return [(PurePath(name).name[:MAX_FILE_NAME_LENGTH], content) for name, content in ordered]


def read_upload(upload: tuple[str, bytes]) -> ParsedGpx:
    """The tracks and waypoints of an uploaded file; GpxError when too large or not GPX."""
    file_name, content = upload
    if len(content) > MAX_GPX_BYTES:
        raise GpxError("Het bestand is groter dan 20 MB.")
    return parse_gpx(content, PurePath(file_name).stem or "Route")


def import_file(
    session: Session, plan_id: int, upload: tuple[str, bytes], author: str, owner_id: int | None
) -> ImportResult:
    """Add the days and waypoints of one GPX file; raise GpxError when it has neither.

    The days' routes belong to owner_id (None: the admin); author names the waypoints."""
    parsed = read_upload(upload)
    if not parsed.tracks and not parsed.waypoints:
        raise GpxError("Het bestand bevat geen route en geen waypoints.")
    for track in parsed.tracks:
        add_day(session, plan_id, new_day(track, upload[0]), owner_id)
    added = [add_gpx_waypoint(session, plan_id, point, author) for point in parsed.waypoints]
    return ImportResult(len(parsed.tracks), sum(added))


def import_files(
    session: Session,
    plan_id: int,
    uploads: list[tuple[str, bytes]],
    author: str,
    owner_id: int | None = None,
) -> ImportResult:
    """Add every readable file in natural name order; collect a message per refused file."""
    total = ImportResult()
    for upload in in_name_order(uploads):
        try:
            result = import_file(session, plan_id, upload, author, owner_id)
        except GpxError as error:
            total.errors.append(f"{upload[0]}: {error}")
            continue
        total.days += result.days
        total.waypoints += result.waypoints
    return total
