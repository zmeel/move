"""Queue, start and finish synchronisation runs, and decide which accounts are due."""

from datetime import datetime, timedelta

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import Insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from move.db.models import Account, SyncRun
from move.db.models.sync import ACTIVE_SYNC_STATUSES

ACTIVE_RUN_CONDITION = SyncRun.status.in_(ACTIVE_SYNC_STATUSES)
INTERRUPTED_MESSAGE = "Onderbroken: de worker is gestopt tijdens de synchronisatie."
RUN_RETENTION = timedelta(days=90)
RUNS_KEPT_PER_ACCOUNT = 10  # what the account page shows, whatever their age


def queued_run_statement(account_id: int) -> Insert:
    """INSERT of a queued run that does nothing when the account has an active run already."""
    return (
        pg_insert(SyncRun)
        .values(account_id=account_id, status="queued")
        .on_conflict_do_nothing(index_elements=["account_id"], index_where=ACTIVE_RUN_CONDITION)
        .returning(SyncRun.id)
    )


def queue_sync(session: Session, account_id: int) -> bool:
    """Ask the worker to synchronise an account; False when one is already queued or running."""
    return session.scalar(queued_run_statement(account_id)) is not None


def active_run(session: Session, account_id: int) -> SyncRun | None:
    """The queued or running run of the account, if any."""
    query = select(SyncRun).where(SyncRun.account_id == account_id, ACTIVE_RUN_CONDITION)
    return session.scalar(query)


def active_or_new_run(session: Session, account_id: int) -> SyncRun | None:
    """The active run, or a new queued one; a run the web app queues meanwhile is used."""
    run = active_run(session, account_id)
    if run is not None:
        return run
    run_id = session.scalar(queued_run_statement(account_id))
    return session.get(SyncRun, run_id) if run_id else active_run(session, account_id)


def start_run(session: Session, account_id: int) -> SyncRun | None:
    """Turn the queued run into a running one, or start a new run; None if one is running."""
    run = active_or_new_run(session, account_id)
    if run is None or run.status == "running":
        return None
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


def delete_old_runs(session: Session, now: datetime) -> int:
    """Delete finished runs older than 90 days, keeping the ten newest of each account."""
    newest_first = (SyncRun.started_at.desc(), SyncRun.id.desc())
    rank = func.row_number().over(partition_by=SyncRun.account_id, order_by=newest_first)
    ranked = select(SyncRun.id, rank.label("rank")).subquery()
    beyond_kept = select(ranked.c.id).where(ranked.c.rank > RUNS_KEPT_PER_ACCOUNT)
    statement = delete(SyncRun).where(
        SyncRun.id.in_(beyond_kept),
        SyncRun.started_at < now - RUN_RETENTION,
        ~ACTIVE_RUN_CONDITION,
    )
    return session.execute(statement).rowcount
