"""Shared notes of a plan or of one of its days: save them without losing someone else's.

Both tables have the same notes columns (SharedNotes). A save names the version it was based
on; when someone saved in between, nothing is stored and the caller shows both texts.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay


@dataclass(frozen=True)
class NotesEdit:
    """New notes, the version they were based on, and who saved them when."""

    text: str
    read_version: int
    author: str
    saved_at: datetime


def save_notes(session: Session, record: Plan | PlanDay, edit: NotesEdit) -> bool:
    """Store the notes only if nobody saved since the version was read; return success."""
    table = type(record)
    statement = (
        update(table)
        .where(table.id == record.id, table.notes_version == edit.read_version)
        .values(
            notes=edit.text,
            notes_version=table.notes_version + 1,
            notes_updated_by=edit.author,
            notes_updated_at=edit.saved_at,
        )
    )
    saved = session.execute(statement).rowcount == 1
    session.refresh(record)
    return saved
