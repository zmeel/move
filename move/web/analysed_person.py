"""Dependency: the people the viewer may see, and the one person the analyses are about."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from move.db.queries.people import Person, list_people
from move.web.dependencies import DatabaseSession
from move.web.person_choice import accounts_of, analysis_person
from move.web.viewer import CurrentViewer, VisibleAccounts


@dataclass(frozen=True)
class PersonChoice:
    """Everyone the viewer may choose from, and the chosen person (None without accounts)."""

    people: list[Person]
    person: Person | None

    @property
    def account_ids(self) -> frozenset[int]:
        """The accounts of the chosen person: the only ones an analysis looks at."""
        return accounts_of(self.person)

    @property
    def key(self) -> str | None:
        """The chosen person as in the URL, to select it in the form."""
        return self.person.key if self.person else None


def analysed_person(
    request: Request, session: DatabaseSession, viewer: CurrentViewer, visible: VisibleAccounts
) -> PersonChoice:
    """The person from ?person=, otherwise the viewer themselves, otherwise the first person."""
    people = list_people(session, visible)
    return PersonChoice(people, analysis_person(people, request.query_params, viewer.user_id))


AnalysedPerson = Annotated[PersonChoice, Depends(analysed_person)]
