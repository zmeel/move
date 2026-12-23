"""The order of the stages of a long route."""

import pytest

from move.planning.stage_order import Stage, natural_key, total_jump_m, travel_order

TENTH_DEGREE_M = 11_119.5  # 6 371 008.8 m x pi / 1800


def stage(key: int, name: str, start_lat: float, end_lat: float) -> Stage:
    """A stage along the meridian of 4 degrees east."""
    return Stage(key, name, (start_lat, 4.0), (end_lat, 4.0))


def test_numbers_in_names_count_by_value() -> None:
    assert sorted(["Etappe 10", "etappe 2"], key=natural_key) == ["etappe 2", "Etappe 10"]


def test_jumps_are_measured_from_end_to_start() -> None:
    stages = [stage(0, "a", 50.0, 50.1), stage(1, "b", 50.2, 50.3), stage(2, "c", 50.3, 50.4)]
    assert total_jump_m(stages) == pytest.approx(TENTH_DEGREE_M, abs=0.1)
    assert total_jump_m(stages[:1]) == 0


def test_the_order_by_name_wins_when_it_jumps_less() -> None:
    stages = [
        stage(0, "Etappe 1", 50.0, 50.1),
        stage(1, "Etappe 10", 50.3, 50.4),
        stage(2, "Etappe 2", 50.2, 50.3),
    ]
    assert [each.key for each in travel_order(stages)] == [0, 2, 1]


def test_the_given_order_stays_when_names_say_nothing() -> None:
    stages = [stage(0, "Zuid", 50.0, 50.1), stage(1, "Midden", 50.1, 50.2)]
    assert [each.key for each in travel_order(stages)] == [0, 1]
