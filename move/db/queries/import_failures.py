"""Remember workouts whose import keeps failing, so the worker stops downloading them."""

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import ImportFailure

MAX_IMPORT_ATTEMPTS = 3


def given_up_hashes(session: Session, account_id: int) -> dict[str, str]:
    """workoutKey -> list item hash of the items that failed MAX_IMPORT_ATTEMPTS times."""
    query = select(ImportFailure.workout_key, ImportFailure.list_item_hash).where(
        ImportFailure.account_id == account_id,
        ImportFailure.attempts >= MAX_IMPORT_ATTEMPTS,
    )
    return {row.workout_key: row.list_item_hash for row in session.execute(query)}


def record_failure(session: Session, account_id: int, workout_key: str, item_hash: str) -> None:
    """Count a failed import; a changed list item starts counting again at 1."""
    statement = insert(ImportFailure).values(
        account_id=account_id, workout_key=workout_key, list_item_hash=item_hash
    )
    same_item = ImportFailure.list_item_hash == statement.excluded.list_item_hash
    changes = {
        "attempts": case((same_item, ImportFailure.attempts + 1), else_=1),
        "list_item_hash": statement.excluded.list_item_hash,
        "last_failed_at": func.now(),
    }
    keys = ["account_id", "workout_key"]
    session.execute(statement.on_conflict_do_update(index_elements=keys, set_=changes))


def clear_failure(session: Session, account_id: int, workout_key: str) -> None:
    """Forget the failures of a workout that has now been imported."""
    session.execute(
        delete(ImportFailure).where(
            ImportFailure.account_id == account_id, ImportFailure.workout_key == workout_key
        )
    )
