"""Which estimated alpha1 levels the profile form gets, and how they are explained."""

from move.analysis.alpha1_estimate import LevelEstimate
from move.web.alpha1_suggestion import estimate_line, usable_values


def estimate(alpha1: float | None) -> LevelEstimate:
    """An estimate from 60 windows below and 70 above in 12 workouts."""
    return LevelEstimate(alpha1, (0.9, 1.1) if alpha1 else None, 60, 70, 12)


def test_only_levels_the_form_accepts_are_filled_in() -> None:
    both = {"alpha1_aerobic": estimate(1.123), "alpha1_anaerobic": estimate(0.551)}
    assert usable_values(both) == {"alpha1_aerobic": 1.12, "alpha1_anaerobic": 0.55}
    upside_down = {"alpha1_aerobic": estimate(0.7), "alpha1_anaerobic": estimate(0.72)}
    assert usable_values(upside_down) == {"alpha1_aerobic": 0.7}
    # 1.7 is above the form's 1.5; the anaerobic level is then checked against 0.75.
    too_high = {"alpha1_aerobic": estimate(1.7), "alpha1_anaerobic": estimate(0.8)}
    assert usable_values(too_high) == {}


def test_the_lines_say_what_the_estimate_rests_on() -> None:
    line = estimate_line("Aerobe drempel", estimate(1.12), 1.12)
    assert line == (
        "Aerobe drempel: α1 1,12 uit 130 vensters in 12 workouts; de middelste helft van de "
        "vensters bij de drempel ligt tussen 0,90 en 1,10."
    )
    missing = estimate_line("Anaerobe drempel", LevelEstimate(None, None, 3, 0, 2), None)
    assert "niet te schatten" in missing and "nu 3 eronder en 0 erboven" in missing
