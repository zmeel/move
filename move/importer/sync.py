"""Synchronise one account with Sports Tracker: list, compare hashes, import what changed.

Incremental and idempotent: a workout is imported when its workoutKey is new or its list
item hash changed. Every workout is committed on its own, so an interrupted run continues
where it stopped. Messages stored in sync_runs are shown in the (Dutch) UI.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from move.db.models import Account, SyncRun
from move.db.queries.accounts import get_account, mark_synced, session_key_of, set_needs_new_key
from move.db.queries.import_failures import (
    MAX_IMPORT_ATTEMPTS,
    clear_failure,
    given_up_hashes,
    record_failure,
)
from move.db.queries.sports import activity_infos
from move.db.queries.sync_runs import finish_run, start_run
from move.db.queries.workouts import known_workout_hashes
from move.importer.summary import list_item_hash
from move.importer.workout_import import ImportContext, try_import_workout
from move.security.encryption import EncryptionKeyError, SecretUnreadableError
from move.sportstracker.client import SportsTrackerClient
from move.sportstracker.errors import AuthenticationError, SportsTrackerError

MAX_CONSECUTIVE_ERRORS = 10
KEY_REJECTED_MESSAGE = "Sports Tracker weigert de sessiesleutel. Vul een nieuwe sleutel in."
UNEXPECTED_ERROR_MESSAGE = "Onverwachte fout. Zie de log van de worker."

ClientFactory = Callable[[str], SportsTrackerClient]
logger = logging.getLogger(__name__)


class SyncAbortedError(Exception):
    """The run cannot go on. The message is Dutch, for the UI."""

    def __init__(self, message: str, needs_new_key: bool = False) -> None:
        super().__init__(message)
        self.needs_new_key = needs_new_key


def workouts_to_import(
    items: list[dict[str, Any]], known_hashes: dict[str, str], given_up: dict[str, str]
) -> list[tuple[dict[str, Any], bool]]:
    """Return (item, is_new) for every new or changed item, newest first.

    Items that failed too often (`given_up`, by workoutKey and hash) are left out until they
    change on Sports Tracker.
    """
    pending = []
    for item in sorted(items, key=lambda entry: entry.get("startTime") or 0, reverse=True):
        known_hash = known_hashes.get(item.get("workoutKey"))
        if given_up.get(item.get("workoutKey")) == list_item_hash(item):
            continue
        if known_hash is None:
            pending.append((item, True))
        elif known_hash != list_item_hash(item):
            pending.append((item, False))
    return pending


def readable_session_key(account: Account) -> str:
    """Return the account's session key, or abort with a reason the user can act on."""
    try:
        session_key = session_key_of(account)
    except EncryptionKeyError as error:
        raise SyncAbortedError("MOVE_ENCRYPTION_KEY ontbreekt of is ongeldig.") from error
    except SecretUnreadableError as error:
        message = "De sessiesleutel is niet te ontsleutelen (andere MOVE_ENCRYPTION_KEY?)."
        raise SyncAbortedError(message, needs_new_key=True) from error
    if not session_key:
        raise SyncAbortedError("Er is geen sessiesleutel ingevuld.", needs_new_key=True)
    return session_key


def partial_error_message(run: SyncRun) -> str | None:
    """Explain skipped workouts, or None when every workout was imported."""
    if not run.error_count:
        return None
    return (
        f"{run.error_count} workout(s) niet geïmporteerd; de volgende keer opnieuw "
        f"(na {MAX_IMPORT_ATTEMPTS} keer niet meer, tot de workout verandert)."
    )


def remember_outcome(context: ImportContext, item: dict[str, Any], imported: bool) -> None:
    """Forget earlier failures of an imported workout, or count this failure."""
    workout_key = item.get("workoutKey")
    if not isinstance(workout_key, str):
        return
    if imported:
        clear_failure(context.session, context.account_id, workout_key)
    else:
        record_failure(context.session, context.account_id, workout_key, list_item_hash(item))


def import_pending(context: ImportContext, run: SyncRun, pending: list) -> None:
    """Import the pending workouts one by one, counting successes and failures."""
    consecutive_errors = 0
    for item, is_new in pending:
        imported = try_import_workout(context, item)
        remember_outcome(context, item, imported)
        consecutive_errors = 0 if imported else consecutive_errors + 1
        run.new_count += imported and is_new
        run.updated_count += imported and not is_new
        run.error_count += not imported
        context.session.commit()
        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            message = f"Gestopt na {MAX_CONSECUTIVE_ERRORS} mislukte workouts op rij."
            raise SyncAbortedError(message)


def synchronise(
    session: Session, run: SyncRun, client_factory: ClientFactory, rawdata_dir: Path
) -> None:
    """Fetch the workout list and import every new or changed workout."""
    account = get_account(session, run.account_id)
    with client_factory(readable_session_key(account)) as client:
        items = client.list_workouts()
        known = known_workout_hashes(session, account.id)
        pending = workouts_to_import(items, known, given_up_hashes(session, account.id))
        logger.info("Account %s: %s workouts, %s to import", account.id, len(items), len(pending))
        context = ImportContext(session, client, account.id, rawdata_dir, activity_infos(session))
        import_pending(context, run, pending)


def synchronise_or_abort(
    session: Session, run: SyncRun, client_factory: ClientFactory, rawdata_dir: Path
) -> None:
    """Run the synchronisation; turn errors of Sports Tracker into a SyncAbortedError."""
    try:
        synchronise(session, run, client_factory, rawdata_dir)
    except AuthenticationError as error:
        raise SyncAbortedError(KEY_REJECTED_MESSAGE, needs_new_key=True) from error
    except SportsTrackerError as error:
        raise SyncAbortedError(f"Sports Tracker gaf een fout: {error}") from error


def close_failed_run(session: Session, run: SyncRun, error: SyncAbortedError) -> None:
    """Undo unfinished work and record why the run failed."""
    session.rollback()
    if error.needs_new_key:
        set_needs_new_key(session, run.account_id, True)
    finish_run(session, run, "failed", str(error))
    logger.warning("Synchronisation of account %s failed: %s", run.account_id, error)


def close_succeeded_run(session: Session, run: SyncRun) -> None:
    """Record a finished run and the moment the account was last synchronised."""
    finish_run(session, run, "succeeded", partial_error_message(run))
    mark_synced(session, run.account_id)


def sync_account(
    session: Session, account_id: int, client_factory: ClientFactory, rawdata_dir: Path
) -> SyncRun | None:
    """Synchronise one account and log the run; None when it is already running."""
    run = start_run(session, account_id)
    if run is None:
        return None
    session.commit()
    try:
        synchronise_or_abort(session, run, client_factory, rawdata_dir)
    except SyncAbortedError as error:
        close_failed_run(session, run, error)
    except Exception:
        close_failed_run(session, run, SyncAbortedError(UNEXPECTED_ERROR_MESSAGE))
        session.commit()
        raise
    else:
        close_succeeded_run(session, run)
    session.commit()
    return run
