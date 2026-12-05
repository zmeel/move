"""FastAPI dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from move.db.models import Account
from move.db.queries.accounts import get_account
from move.db.session import get_session

HTTP_NOT_FOUND = 404

DatabaseSession = Annotated[Session, Depends(get_session)]


async def form_fields(request: Request) -> dict[str, str]:
    """Return the submitted form fields as plain text values."""
    form = await request.form()
    return {name: value for name, value in form.items() if isinstance(value, str)}


FormFields = Annotated[dict[str, str], Depends(form_fields)]


def existing_account(account_id: int, session: DatabaseSession) -> Account:
    """Return the account from the URL, or answer 404."""
    account = get_account(session, account_id)
    if account is None:
        raise HTTPException(HTTP_NOT_FOUND, "Dit account bestaat niet.")
    return account


ExistingAccount = Annotated[Account, Depends(existing_account)]
