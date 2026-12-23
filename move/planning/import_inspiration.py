"""Add uploaded GPX files to someone's collection of inspiration routes: every track becomes a
route. Waypoints are left out: they are someone else's places, not those of a trip.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from move.db.queries.inspiration import add_inspiration
from move.planning.gpx import GpxError
from move.planning.import_gpx import in_name_order, new_day, read_upload


@dataclass
class InspirationImport:
    """How many routes were added, and a message per refused file."""

    routes: int = 0
    errors: list[str] = field(default_factory=list)


def import_inspiration_file(
    session: Session, upload: tuple[str, bytes], owner_id: int | None
) -> int:
    """Add the routes of one GPX file and return how many; GpxError when it has none."""
    tracks = read_upload(upload).tracks
    if not tracks:
        raise GpxError("Het bestand bevat geen route.")
    for track in tracks:
        add_inspiration(session, new_day(track, upload[0]), owner_id)
    return len(tracks)


def import_inspirations(
    session: Session, uploads: list[tuple[str, bytes]], owner_id: int | None
) -> InspirationImport:
    """Add the routes of every readable file; collect a message per refused file."""
    total = InspirationImport()
    for upload in in_name_order(uploads):
        try:
            total.routes += import_inspiration_file(session, upload, owner_id)
        except GpxError as error:
            total.errors.append(f"{upload[0]}: {error}")
    return total
