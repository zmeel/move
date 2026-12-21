"""Who is looking: the admin from .env or a user from the database, and what they may see.

The admin sees and manages everything. A user manages only their own Sports Tracker
accounts and sees only their workouts, unless the admin lets them see all workouts. A user
who sees only the map and the plans has no accounts, sees the workouts of everyone on the map
and may open nothing else (move.web.map_and_plans_access).
"""

import hmac
from dataclasses import dataclass
from typing import Annotated, NoReturn

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import Account
from move.db.queries.users import get_user, owned_account_ids
from move.db.session import get_session
from move.web.auth import LoginRequiredError, admin_login_key
from move.web.map_and_plans_access import check_map_and_plans_path

HTTP_FORBIDDEN = 403


class PasswordChangeRequiredError(Exception):
    """The user logged in with a temporary password and must choose a new one first."""


@dataclass(frozen=True)
class Viewer:
    """The logged-in person; `user_id` is None for the admin."""

    username: str
    user_id: int | None
    can_see_all: bool
    must_change_password: bool = False
    map_and_plans_only: bool = False

    @property
    def may_open_workouts(self) -> bool:
        """Whether links to a workout page lead anywhere for this viewer."""
        return not self.map_and_plans_only

    @property
    def is_admin(self) -> bool:
        """The admin is the only viewer without a row in the users table."""
        return self.user_id is None

    def may_manage(self, account: Account) -> bool:
        """The admin manages every account, a user only their own."""
        return self.is_admin or account.user_id == self.user_id


def log_out_now(request: Request) -> NoReturn:
    """End the session and send the visitor to the login page."""
    request.session.clear()
    raise LoginRequiredError


def admin_viewer(request: Request, username: str) -> Viewer:
    """The admin, while the name and password hash in .env are those of the login."""
    if username != get_settings().admin_username:
        log_out_now(request)
    if not hmac.compare_digest(request.session.get("admin_key", ""), admin_login_key()):
        log_out_now(request)
    return Viewer(username, None, can_see_all=True)


def user_viewer(request: Request, session: Session, user_id: int) -> Viewer:
    """A user, read again on every request: deleted, or a new password since: logged out."""
    user = get_user(session, user_id)
    if user is None or request.session.get("session_version") != user.session_version:
        log_out_now(request)
    only_map_and_plans = user.map_and_plans_only
    can_see_all = user.can_see_all and not only_map_and_plans  # never the competition
    return Viewer(
        user.username, user.id, can_see_all, user.must_change_password, only_map_and_plans
    )


def logged_in_viewer(request: Request, session: Annotated[Session, Depends(get_session)]) -> Viewer:
    """Dependency: the logged-in viewer, also one who must still change their password."""
    username = request.session.get("user")
    if not username:
        raise LoginRequiredError
    user_id = request.session.get("user_id")
    if user_id is None:
        viewer = admin_viewer(request, username)
    else:
        viewer = user_viewer(request, session, user_id)
    request.state.viewer = viewer  # for the menu in base.html
    return viewer


def current_viewer(
    request: Request, viewer: Annotated[Viewer, Depends(logged_in_viewer)]
) -> Viewer:
    """Dependency for every page: the viewer, once a temporary password has been replaced,
    on a page they may open."""
    if viewer.must_change_password:
        raise PasswordChangeRequiredError
    if viewer.map_and_plans_only:
        check_map_and_plans_path(request.url.path)
    return viewer


CurrentViewer = Annotated[Viewer, Depends(current_viewer)]


def require_admin(viewer: CurrentViewer) -> Viewer:
    """Dependency for the admin's pages (settings, users): others get 403."""
    if not viewer.is_admin:
        raise HTTPException(HTTP_FORBIDDEN, "Alleen de beheerder kan dit.")
    return viewer


def require_see_all(viewer: CurrentViewer) -> Viewer:
    """Dependency for pages that compare everyone (the competition): others get 403."""
    if not viewer.can_see_all:
        raise HTTPException(HTTP_FORBIDDEN, "Alleen voor wie alles mag zien.")
    return viewer


def viewer_of(request: Request) -> Viewer | None:
    """The viewer of this request for templates, or None when nobody is logged in."""
    return getattr(request.state, "viewer", None)


def visible_account_ids(
    viewer: CurrentViewer, session: Annotated[Session, Depends(get_session)]
) -> frozenset[int] | None:
    """Dependency: the accounts whose workouts the viewer may see; None means all."""
    if viewer.can_see_all or viewer.map_and_plans_only:  # the latter: only on the map
        return None
    return owned_account_ids(session, viewer.user_id)


VisibleAccounts = Annotated[frozenset[int] | None, Depends(visible_account_ids)]


def managed_account_ids(session: Session, viewer: Viewer) -> frozenset[int] | None:
    """The accounts the viewer may change and synchronise; None means all (the admin)."""
    if viewer.is_admin:
        return None
    return owned_account_ids(session, viewer.user_id)
