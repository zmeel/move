"""FastAPI dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from move.db.models import Account
from move.db.queries.accounts import get_account
from move.db.queries.workout_detail import workout_account_id
from move.db.session import get_session
from move.web.viewer import CurrentViewer, VisibleAccounts

HTTP_NOT_FOUND = 404
JSON_TYPE = "application/json"

DatabaseSession = Annotated[Session, Depends(get_session)]


async def form_fields(request: Request) -> dict[str, str]:
    """Return the submitted form fields as plain text values."""
    form = await request.form()
    return {name: value for name, value in form.items() if isinstance(value, str)}


FormFields = Annotated[dict[str, str], Depends(form_fields)]


def wants_json(request: Request) -> bool:
    """Whether a script of the page sent this form, to stay on the page as it is."""
    return JSON_TYPE in request.headers.get("accept", "")


def existing_account(account_id: int, session: DatabaseSession, viewer: CurrentViewer) -> Account:
    """The account from the URL if the viewer may manage it; otherwise 404 (as if not there)."""
    account = get_account(session, account_id)
    if account is None or not viewer.may_manage(account):
        raise HTTPException(HTTP_NOT_FOUND, "Dit account bestaat niet.")
    return account


ExistingAccount = Annotated[Account, Depends(existing_account)]


def visible_workout_id(workout_id: int, session: DatabaseSession, visible: VisibleAccounts) -> int:
    """The workout id from the URL if the viewer may see it; otherwise 404."""
    account_id = workout_account_id(session, workout_id)
    if account_id is None or (visible is not None and account_id not in visible):
        raise HTTPException(HTTP_NOT_FOUND, "Deze workout bestaat niet.")
    return workout_id


VisibleWorkoutId = Annotated[int, Depends(visible_workout_id)]
