"""Choices for the filters on list screens: accounts and sports."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Account, SportType


def account_choices(
    session: Session, visible_account_ids: frozenset[int] | None
) -> list[tuple[int, str]]:
    """Return (id, name) of the accounts the viewer may see (None: all), by name."""
    query = select(Account.id, Account.display_name).order_by(Account.display_name)
    if visible_account_ids is not None:
        query = query.where(Account.id.in_(visible_account_ids))
    return [(row.id, row.display_name) for row in session.execute(query)]


def sport_choices(session: Session) -> list[tuple[str, str]]:
    """Return (code, Dutch name) of every sport, in the order of the seed (walking first)."""
    query = select(SportType.code, SportType.name_nl).order_by(SportType.id)
    return [(row.code, row.name_nl) for row in session.execute(query)]
