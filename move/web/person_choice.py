"""Which person the map and the analyses show. Pure: people and URL parameters in, choice out.

Analyses are about one person, because load, zones and the guideline are personal; the map
and the Verkennen tab (which does not use this choice) can show everyone together.
"""

from collections.abc import Mapping

from move.db.queries.people import Person

PERSON_PARAMETER = "person"


def requested_person(people: list[Person], parameters: Mapping[str, str]) -> Person | None:
    """The person chosen in the URL, or None when none (or an unknown one) is chosen."""
    key = parameters.get(PERSON_PARAMETER)
    return next((person for person in people if person.key == key), None)


def own_person(people: list[Person], user_id: int | None) -> Person | None:
    """The viewer as a person (user_id None: the admin), or None without own accounts."""
    return next((person for person in people if person.user_id == user_id), None)


def analysis_person(
    people: list[Person], parameters: Mapping[str, str], user_id: int | None
) -> Person | None:
    """The chosen person; otherwise the viewer, or the first person. None without accounts."""
    chosen = requested_person(people, parameters) or own_person(people, user_id)
    return chosen or (people[0] if people else None)


def accounts_of(person: Person | None) -> frozenset[int]:
    """The accounts of one person; none at all when there is no person to show."""
    return person.account_ids if person else frozenset()


def map_accounts(
    people: list[Person], parameters: Mapping[str, str], visible: frozenset[int] | None
) -> frozenset[int] | None:
    """The accounts on the map: of the chosen person, or all visible accounts ('Alle')."""
    person = requested_person(people, parameters)
    return person.account_ids if person else visible
