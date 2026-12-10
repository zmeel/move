"""Names of the parts of split routes, and elevations filled in where a GPX lacks them."""

from move.planning.part_names import MAX_DAY_NAME_LENGTH, as_part, base_name, renumbered
from move.planning.route_points import filled_elevations


def test_parts_of_a_route_are_numbered_in_order() -> None:
    names = [as_part("Ardèche"), as_part("Ardèche"), "Dag 2"]
    assert renumbered(names) == ["Ardèche (deel 1)", "Ardèche (deel 2)", "Dag 2"]
    assert renumbered(["A (deel 1)", "B", "A (deel 3)"]) == ["A (deel 1)", "B", "A (deel 2)"]


def test_a_route_with_one_part_left_gets_its_name_back() -> None:
    assert renumbered(["A (deel 1)", "B (deel 2)", "B (deel 3)"]) == [
        "A",
        "B (deel 1)",
        "B (deel 2)",
    ]
    assert base_name("Lus (deel 2)") == "Lus"
    assert base_name("Deel 2") == "Deel 2"


def test_missing_elevations_take_the_nearest_earlier_value() -> None:
    assert filled_elevations([None, 10.0, None, 14.0, None]) == [10.0, 10.0, 10.0, 14.0, 14.0]
    assert filled_elevations([None, None]) is None
    assert filled_elevations([]) is None


def test_parts_of_a_name_at_the_column_limit_still_fit() -> None:
    long_name = "x" * MAX_DAY_NAME_LENGTH
    names = renumbered([as_part(long_name), as_part(long_name)])
    assert all(len(name) <= MAX_DAY_NAME_LENGTH for name in names)
    assert names[1].endswith(" (deel 2)") and base_name(names[0]) == base_name(names[1])


def test_routes_from_different_files_with_the_same_name_are_numbered_apart() -> None:
    names = [as_part("Lus"), as_part("Lus"), as_part("Lus"), as_part("Lus")]
    sources = ["zaterdag.gpx", "zaterdag.gpx", "zondag.gpx", "zondag.gpx"]
    assert renumbered(names, sources) == [
        "Lus (deel 1)",
        "Lus (deel 2)",
        "Lus (deel 1)",
        "Lus (deel 2)",
    ]
