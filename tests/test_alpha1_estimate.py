"""Estimating alpha1 at a threshold from windows relative to each workout's threshold."""

import pytest

from move.analysis.alpha1_estimate import (
    SessionWindows,
    core_spread,
    level_at_threshold,
    value_at_zero,
)


def falling_session(threshold_bpm: float) -> SessionWindows:
    """Windows from 9 bpm below to 9 bpm above the threshold; alpha1 = 1.0 - 0.02 x (relative)."""
    relative = [float(step) for step in range(-9, 10)]
    return SessionWindows(
        hr_bpm=[threshold_bpm + x for x in relative],
        alpha1=[1.0 - 0.02 * x for x in relative],
        threshold_bpm=threshold_bpm,
    )


def test_the_line_through_the_windows_gives_alpha1_at_the_threshold() -> None:
    # Ten workouts with thresholds 140..149: relative to their own threshold all lie on one line.
    estimate = level_at_threshold([falling_session(140.0 + n) for n in range(10)])
    assert estimate.alpha1 == pytest.approx(1.0)
    assert (estimate.below_count, estimate.above_count, estimate.session_count) == (90, 100, 10)
    # Within 2.5 bpm: 0.96, 0.98, 1.0, 1.02, 1.04 ten times each; quartiles at positions
    # 51 x 0.25 = 12.75 and 51 x 0.75 = 38.25 of the sorted values: 0.98 and 1.02.
    assert estimate.spread == pytest.approx((0.98, 1.02))


def test_the_line_is_not_pulled_by_more_windows_on_one_side() -> None:
    # alpha1 = 0.8 - 0.01 x with x = -8, -6, -4, 2: mean x = -4, the line still gives 0.8 at 0.
    pairs = [(x, 0.8 - 0.01 * x) for x in (-8.0, -6.0, -4.0, 2.0)]
    assert value_at_zero(pairs) == pytest.approx(0.8)
    assert core_spread(pairs) is None  # one window within 2.5 bpm


def test_too_few_workouts_or_windows_on_one_side_give_no_estimate() -> None:
    assert level_at_threshold([falling_session(140.0) for _ in range(9)]).alpha1 is None
    only_below = SessionWindows([130.0] * 60, [1.0] * 60, 135.0)
    estimate = level_at_threshold([only_below] * 10)
    assert estimate.alpha1 is None and (estimate.below_count, estimate.above_count) == (600, 0)
