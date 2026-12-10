"""Check a login: first the admin from .env, then the users in the database.

An unknown username costs as much time as a wrong password, so the login form does not
reveal which usernames exist.
"""

import logging
from dataclasses import dataclass
from functools import cache

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from move.db.queries.users import find_user
from move.security.passwords import hash_password, verify_password
from move.web.auth import admin_credentials_valid, admin_login_key

UNKNOWN_USER_PASSWORD = "no user has this password"  # only hashed, to spend the same time

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoginIdentity:
    """Who logged in: `user_id` is None for the admin."""

    username: str
    user_id: int | None
    session_version: int = 0


@cache
def unknown_user_hash() -> str:
    """A hash to check against when the username does not exist (computed once)."""
    return hash_password(UNKNOWN_USER_PASSWORD)


def user_identity(session: Session, username: str, password: str) -> LoginIdentity | None:
    """The database user with this name and password, or None."""
    user = find_user(session, username)
    if user is None:
        verify_password(password, unknown_user_hash())
        return None
    if not verify_password(password, user.password_hash):
        return None
    return LoginIdentity(user.username, user.id, user.session_version)


def authenticate(session: Session, username: str, password: str) -> LoginIdentity | None:
    """The identity behind a correct username and password, or None."""
    if admin_credentials_valid(username, password):
        return LoginIdentity(username, None)
    try:
        return user_identity(session, username, password)
    except SQLAlchemyError:
        logger.warning("Database unavailable: only the admin can log in")
        return None


def start_session(session_data: dict, identity: LoginIdentity) -> None:
    """Start a fresh session cookie for the identity (a new CSRF token follows)."""
    session_data.clear()
    session_data.update(user=identity.username, user_id=identity.user_id)
    if identity.user_id is None:
        session_data["admin_key"] = admin_login_key()
    else:
        session_data["session_version"] = identity.session_version
