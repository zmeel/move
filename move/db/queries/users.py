"""Users who log in besides the admin: create, find, change and delete them."""

from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from move.db.models import Account, User
from move.security.passwords import hash_password


@dataclass(frozen=True)
class UserOverview:
    """A user with the number of Sports Tracker accounts that belong to them."""

    user: User
    account_count: int


def normalize_username(username: str) -> str:
    """Usernames are stored in lower case without surrounding spaces."""
    return username.strip().lower()


def get_user(session: Session, user_id: int) -> User | None:
    """Return the user, or None when it does not exist."""
    return session.get(User, user_id)


def find_user(session: Session, username: str) -> User | None:
    """Return the user with this name (case does not matter), or None."""
    query = select(User).where(User.username == normalize_username(username))
    return session.scalar(query)


def create_user(
    session: Session, username: str, temporary_password: str, map_and_plans_only: bool = False
) -> User:
    """Add a user who must choose a new password at the first login."""
    user = User(
        username=normalize_username(username), password_hash=hash_password(temporary_password)
    )
    user.must_change_password = True
    user.map_and_plans_only = map_and_plans_only
    session.add(user)
    session.flush()
    return user


def set_password(session: Session, user: User, password: str, must_change: bool) -> None:
    """Store a new password; `must_change` makes it a temporary one. Other sessions end."""
    user.password_hash = hash_password(password)
    user.must_change_password = must_change
    user.session_version = User.session_version + 1
    session.flush()


def set_users_who_see_all(session: Session, user_ids: set[int]) -> None:
    """Exactly the given users may see the workouts of all accounts; the others only their own."""
    session.execute(update(User).values(can_see_all=User.id.in_(user_ids)))
    session.flush()


def set_map_and_plans_users(session: Session, user_ids: set[int]) -> None:
    """Exactly the given users see only the map and the plans; the others are ordinary users."""
    session.execute(update(User).values(map_and_plans_only=User.id.in_(user_ids)))
    session.flush()


def users_with_accounts(session: Session, user_ids: set[int]) -> list[str]:
    """The names of those users who own Sports Tracker accounts, by name."""
    query = (
        select(User.username)
        .join(Account, Account.user_id == User.id)
        .where(User.id.in_(user_ids))
        .distinct()
        .order_by(User.username)
    )
    return list(session.scalars(query))


def delete_user(session: Session, user: User) -> None:
    """Delete a user; the database refuses while accounts still belong to them."""
    session.delete(user)
    session.flush()


def list_users(session: Session) -> list[UserOverview]:
    """Every user by name, with their number of accounts."""
    account_count = func.count(Account.id).label("account_count")
    query = select(User, account_count).outerjoin(Account, Account.user_id == User.id)
    rows = session.execute(query.group_by(User.id).order_by(User.username))
    return [UserOverview(row.User, row.account_count) for row in rows]


def user_choices(session: Session) -> list[tuple[int, str]]:
    """(id, username) of every user, by name: the possible owners of an account."""
    query = select(User.id, User.username).order_by(User.username)
    return [(row.id, row.username) for row in session.execute(query)]


def account_owner_choices(session: Session) -> list[tuple[int, str]]:
    """(id, username) of the users who may own an account: not those who see only the map and
    the plans."""
    query = select(User.id, User.username).where(User.map_and_plans_only.is_(False))
    return [(row.id, row.username) for row in session.execute(query.order_by(User.username))]


def owned_account_ids(session: Session, user_id: int) -> frozenset[int]:
    """The ids of the accounts that belong to a user."""
    query = select(Account.id).where(Account.user_id == user_id)
    return frozenset(session.scalars(query))
