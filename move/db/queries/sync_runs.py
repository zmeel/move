"""Queue, start and finish synchronisation runs, and decide which accounts are due."""

from datetime import datetime, timedelta

from sqlalchemy import exists, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from move.db.models import Account, SyncRun
from move.db.models.sync import ACTIVE_SYNC_STATUSES

ACTIVE_RUN_CONDITION = SyncRun.status.in_(ACTIVE_SYNC_STATUSES)
INTERRUPTED_MESSAGE = "Onderbroken: de worker is gestopt tijdens de synchronisatie."


def queue_sync(session: Session, account_id: int) -> bool:
    """Ask the worker to synchronise an account; False when one is already queued or running."""
    statement = (
        pg_insert(SyncRun)
        .values(account_id=account_id, status="queued")
        .on_conflict_do_nothing(index_elements=["account_id"], index_where=ACTIVE_RUN_CONDITION)
        .returning(SyncRun.id)
    )
    return session.scalar(statement) is not None


def start_run(session: Session, account_id: int) -> SyncRun | None:
    """Turn the queued run into a running one, or start a new run; None if one is running."""
    run = session.scalar(
        select(SyncRun).where(SyncRun.account_id == account_id, ACTIVE_RUN_CONDITION)
    )
    if run is not None and run.status == "running":
        return None
    if run is None:
        run_id = session.scalar(insert(SyncRun).values(account_id=account_id).returning(SyncRun.id))
        run = session.get(SyncRun, run_id)
    run.status, run.started_at = "running", func.now()
    session.flush()
    return run


def finish_run(session: Session, run: SyncRun, status: str, message: str | None = None) -> None:
    """Close a run with its final status and, for a failure, the reason."""
    run.status = status
    run.finished_at = func.now()
    run.error_message = message
    session.flush()


def fail_interrupted_runs(session: Session) -> int:
    """Mark runs left 'running' by a stopped worker as failed; return how many."""
    statement = (
        update(SyncRun)
        .where(SyncRun.status == "running")
        .values(status="failed", finished_at=func.now(), error_message=INTERRUPTED_MESSAGE)
    )
    return session.execute(statement).rowcount


def accounts_due(session: Session, now: datetime, interval: timedelta) -> list[int]:
    """Active accounts with a queued run, or whose last run started longer than interval ago."""
    queued = exists().where(SyncRun.account_id == Account.id, SyncRun.status == "queued")
    recent = exists().where(SyncRun.account_id == Account.id, SyncRun.started_at > now - interval)
    scheduled = ~Account.needs_new_key & ~recent
    query = select(Account.id).where(Account.is_active, queued | scheduled).order_by(Account.id)
    return list(session.scalars(query))


def recent_runs(session: Session, account_id: int, limit: int = 10) -> list[SyncRun]:
    """Return the latest runs of an account, newest first."""
    query = (
        select(SyncRun)
        .where(SyncRun.account_id == account_id)
        .order_by(SyncRun.started_at.desc(), SyncRun.id.desc())
        .limit(limit)
    )
    return list(session.scalars(query))


def queue_active_accounts(session: Session) -> int:
    """Queue a synchronisation for every active account; return how many were queued."""
    account_ids = session.scalars(select(Account.id).where(Account.is_active))
    return sum(queue_sync(session, account_id) for account_id in account_ids)
