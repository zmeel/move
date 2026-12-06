"""Which person the map and the analyses show: pure choice between people."""

from move.db.queries.people import Person, person_from
from move.web.person_choice import accounts_of, analysis_person, map_accounts, requested_person

ADMIN = Person(None, "Mijn account", frozenset({1}))
PIET = Person(7, "Piets account", frozenset({2, 3}))
PEOPLE = [ADMIN, PIET]
ALL_VISIBLE = frozenset({1, 2, 3})


def test_a_person_is_named_after_their_accounts_in_alphabetical_order() -> None:
    person = person_from(7, [("Werk", 3), ("Hardlopen", 2)])
    assert person.name == "Hardlopen + Werk"
    assert person.account_ids == {2, 3} and person.key == "7"
    assert person_from(None, [("Mijn account", 1)]).key == "admin"


def test_only_a_known_person_in_the_url_is_chosen() -> None:
    assert requested_person(PEOPLE, {"person": "7"}) == PIET
    assert requested_person(PEOPLE, {"person": "admin"}) == ADMIN
    assert requested_person(PEOPLE, {"person": "99"}) is None
    assert requested_person(PEOPLE, {}) is None


def test_analyses_show_the_chosen_person_otherwise_the_viewer() -> None:
    assert analysis_person(PEOPLE, {"person": "7"}, None) == PIET
    assert analysis_person(PEOPLE, {}, None) == ADMIN
    assert analysis_person(PEOPLE, {"person": "99"}, 7) == PIET


def test_analyses_fall_back_to_the_first_person_and_never_to_everyone() -> None:
    assert analysis_person(PEOPLE, {}, 42) == ADMIN
    assert analysis_person([], {}, None) is None
    assert accounts_of(None) == frozenset()
    assert accounts_of(PIET) == {2, 3}


def test_the_map_shows_everyone_unless_a_person_is_chosen() -> None:
    assert map_accounts(PEOPLE, {}, ALL_VISIBLE) == ALL_VISIBLE
    assert map_accounts(PEOPLE, {"person": ""}, None) is None
    assert map_accounts(PEOPLE, {"person": "7"}, ALL_VISIBLE) == {2, 3}
