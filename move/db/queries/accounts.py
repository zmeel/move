"""Sports Tracker accounts: create, change, delete, and the state of their synchronisation."""

from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from move.db.models import Account, SyncRun, Workout
from move.security.encryption import decrypt_secret, encrypt_secret


@dataclass(frozen=True)
class AccountOverview:
    """An account with the numbers the accounts screen shows."""

    account: Account
    workout_count: int
    last_run: SyncRun | None


def get_account(session: Session, account_id: int) -> Account | None:
    """Return the account, or None when it does not exist."""
    return session.get(Account, account_id)


def display_name_taken(session: Session, display_name: str, except_id: int | None = None) -> bool:
    """True when another account already has this name."""
    query = select(Account.id).where(func.lower(Account.display_name) == display_name.lower())
    if except_id is not None:
        query = query.where(Account.id != except_id)
    return session.scalar(query) is not None


def create_account(
    session: Session, display_name: str, session_key: str, user_id: int | None = None
) -> Account:
    """Add an account of a user (None: the admin); the session key is stored encrypted."""
    account = Account(display_name=display_name, auth_method="session_key", user_id=user_id)
    account.encrypted_session_key = encrypt_secret(session_key)
    session.add(account)
    session.flush()
    return account


def update_account(
    session: Session, account: Account, display_name: str, is_active: bool, session_key: str | None
) -> None:
    """Change name and active state; a new session key replaces the old one."""
    account.display_name = display_name
    account.is_active = is_active
    if session_key:
        account.encrypted_session_key = encrypt_secret(session_key)
        account.needs_new_key = False
    session.flush()


def set_account_owner(session: Session, account: Account, user_id: int | None) -> None:
    """Give the account to a user (None: the admin)."""
    account.user_id = user_id
    session.flush()


def delete_account(session: Session, account: Account) -> None:
    """Delete an account with all its workouts (the raw files stay on disk)."""
    session.delete(account)
    session.flush()


def session_key_of(account: Account) -> str | None:
    """Return the decrypted session key, or None when the account has none."""
    if account.encrypted_session_key is None:
        return None
    return decrypt_secret(account.encrypted_session_key)


def set_needs_new_key(session: Session, account_id: int, needs_new_key: bool) -> None:
    """Record whether Sports Tracker rejected the account's session key."""
    statement = update(Account).where(Account.id == account_id)
    session.execute(statement.values(needs_new_key=needs_new_key))


def mark_synced(session: Session, account_id: int) -> None:
    """Record that the account was synchronised successfully just now."""
    statement = update(Account).where(Account.id == account_id)
    session.execute(statement.values(last_synced_at=func.now(), needs_new_key=False))


def last_run_of(session: Session, account_id: int) -> SyncRun | None:
    """Return the most recent synchronisation run of an account."""
    query = select(SyncRun).where(SyncRun.account_id == account_id)
    return session.scalar(query.order_by(SyncRun.started_at.desc(), SyncRun.id.desc()).limit(1))


def account_overviews(
    session: Session, account_ids: frozenset[int] | None
) -> list[AccountOverview]:
    """The accounts (None: all) with their number of workouts and last run, by name."""
    count_query = select(Workout.account_id, func.count().label("workouts"))
    counts = {
        row.account_id: row.workouts
        for row in session.execute(count_query.group_by(Workout.account_id))
    }
    query = select(Account).order_by(Account.display_name)
    if account_ids is not None:
        query = query.where(Account.id.in_(account_ids))
    accounts = session.scalars(query)
    return [
        AccountOverview(account, counts.get(account.id, 0), last_run_of(session, account.id))
        for account in accounts
    ]


def set_zone_model(session: Session, account: Account, zone_model: dict | None) -> None:
    """Give the account its own zone model (JSON), or None to use the default one."""
    account.zone_model = zone_model
    session.flush()
