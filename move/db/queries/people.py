"""People: the owners of the Sports Tracker accounts, named after their accounts.

A person is a user, or the admin for accounts without a user. Analyses are about one
person; the map, the competition and the Verkennen tab can show several people.
"""

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Account

ADMIN_KEY = "admin"  # the person in the URL for the accounts of the admin
NAME_SEPARATOR = " + "  # between the account names of one person


@dataclass(frozen=True)
class Person:
    """An owner with their accounts; `user_id` is None for the admin."""

    user_id: int | None
    name: str
    account_ids: frozenset[int]

    @property
    def key(self) -> str:
        """The value of `person` in the URL: the user id, or 'admin'."""
        return ADMIN_KEY if self.user_id is None else str(self.user_id)


def person_from(user_id: int | None, accounts: list[tuple[str, int]]) -> Person:
    """A person named after their accounts in alphabetical order, e.g. 'Hardlopen + Werk'."""
    names = sorted(name for name, _ in accounts)
    account_ids = frozenset(account_id for _, account_id in accounts)
    return Person(user_id, NAME_SEPARATOR.join(names), account_ids)


def list_people(session: Session, visible_account_ids: frozenset[int] | None) -> list[Person]:
    """The owners of the visible accounts (None: all accounts), by name."""
    query = select(Account.id, Account.user_id, Account.display_name)
    if visible_account_ids is not None:
        query = query.where(Account.id.in_(visible_account_ids))
    accounts: dict[int | None, list[tuple[str, int]]] = defaultdict(list)
    for row in session.execute(query):
        accounts[row.user_id].append((row.display_name, row.id))
    found = [person_from(user_id, rows) for user_id, rows in accounts.items()]
    return sorted(found, key=lambda person: person.name)
