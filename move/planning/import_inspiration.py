"""Add uploaded GPX files to someone's collection of inspiration routes. The tracks become one
route per file, one route together, or a route each (JoinMode). Joined tracks stay parts of the
route: the gaps between them (a ferry, a train) are left open. Waypoints are left out: they are
someone else's places, not those of a trip.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePath

from sqlalchemy.orm import Session

from move.db.models.inspiration import MAX_INSPIRATION_NAME_LENGTH
from move.db.queries.inspiration import NewInspiration, add_inspiration
from move.db.queries.plan_days import NewDay
from move.planning.gpx import GpxError
from move.planning.import_gpx import MAX_FILE_NAME_LENGTH, in_name_order, new_day, read_upload
from move.planning.stage_order import Stage, travel_order


class JoinMode(StrEnum):
    """Which tracks of an upload become one route."""

    PER_FILE = "file"
    ALL = "all"
    SEPARATE = "separate"


@dataclass(frozen=True)
class Joining:
    """What to join; name is for one route from everything (empty: the name of the first file)."""

    mode: JoinMode = JoinMode.PER_FILE
    name: str = ""


@dataclass
class InspirationImport:
    """How many routes were added, from how many tracks, and a message per refused file."""

    routes: int = 0
    tracks: int = 0
    errors: list[str] = field(default_factory=list)


def file_tracks(upload: tuple[str, bytes]) -> list[NewDay]:
    """The tracks of one GPX file, each with its climbing; GpxError when it has none."""
    tracks = read_upload(upload).tracks
    if not tracks:
        raise GpxError("Het bestand bevat geen route.")
    return [new_day(track, upload[0]) for track in tracks]


def in_travel_order(tracks: list[NewDay]) -> list[NewDay]:
    """The tracks in the order they follow each other."""
    stages = []
    for index, track in enumerate(tracks):
        first, last = track.points[0], track.points[-1]
        stages.append(Stage(index, track.name, (first.lat, first.lon), (last.lat, last.lon)))
    return [tracks[stage.key] for stage in travel_order(stages)]


def source_text(file_names: list[str]) -> str:
    """The file, or 'a.gpx en 113 andere' when the route comes from more files."""
    if len(file_names) == 1:
        return file_names[0]
    others = f" en {len(file_names) - 1} andere"
    return file_names[0][: MAX_FILE_NAME_LENGTH - len(others)] + others


def joined_route(files: list[list[NewDay]], name: str = "") -> NewInspiration:
    """One route from all tracks of these files. Without a name: that of the only track, or of
    the first file."""
    tracks = [track for file in files for track in file]
    source_files = [file[0].source_file for file in files]
    own_name = tracks[0].name if len(tracks) == 1 else PurePath(source_files[0]).stem
    route_name = (name or own_name)[:MAX_INSPIRATION_NAME_LENGTH]
    return NewInspiration(route_name, source_text(source_files), in_travel_order(tracks))


def new_routes(files: list[list[NewDay]], joining: Joining) -> list[NewInspiration]:
    """The routes to add: the tracks per file, joined as asked."""
    if not files:
        return []
    if joining.mode is JoinMode.ALL:
        return [joined_route(files, joining.name)]
    if joining.mode is JoinMode.PER_FILE:
        return [joined_route([file]) for file in files]
    return [joined_route([[track]]) for file in files for track in file]


def import_inspirations(
    session: Session,
    uploads: list[tuple[str, bytes]],
    owner_id: int | None,
    joining: Joining | None = None,
) -> InspirationImport:
    """Add the routes of every readable file; collect a message per refused file."""
    total, files = InspirationImport(), []
    for upload in in_name_order(uploads):
        try:
            files.append(file_tracks(upload))
        except GpxError as error:
            total.errors.append(f"{upload[0]}: {error}")
    for route in new_routes(files, joining or Joining()):
        add_inspiration(session, route, owner_id)
        total.routes += 1
        total.tracks += len(route.parts)
    return total
