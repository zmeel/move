"""DFA alpha1 of RR intervals: artefacts, the fluctuation of a box, the scaling exponent, the
windows over a workout and the heart rate at alpha1 = 0.75, with values worked out by hand."""

import random
from math import sqrt

import pytest

from move.analysis.dfa import (
    dfa_alpha1,
    fluctuation,
    integrated_profile,
    prefix_sums,
    scaling_exponent,
)
from move.analysis.dfa_summary import (
    Alpha1Levels,
    dfa_summary,
    hrvt1_bpm,
    line_crossing,
    zone_times_s,
)
from move.analysis.dfa_windows import DfaWindow, dfa_windows, window_starts_s
from move.analysis.rr_artefacts import artefact_flags

SEED = 7


def noisy_rr(count: int, mean_ms: float = 800.0, spread_ms: float = 20.0) -> list[float]:
    """Beats around mean_ms with independent noise (white noise: alpha1 about 0.5)."""
    generator = random.Random(SEED)
    return [mean_ms + generator.gauss(0.0, spread_ms) for _ in range(count)]


def test_the_profile_sums_the_deviations_from_the_mean() -> None:
    # mean 800: deviations -100, +100, -100, +100; running sums -100, 0, -100, 0
    assert integrated_profile([700, 900, 700, 900]) == [-100.0, 0.0, -100.0, 0.0]


def test_one_box_leaves_the_residual_of_its_line() -> None:
    # y = 0, 1, 0, 1 on x = 0..3: Syy(centred) = 1, Sxy(centred) = 1, Sxx = 5,
    # RSS = 1 - 1/5 = 0.8 and F(4) = sqrt(0.8 / 4) = sqrt(0.2).
    sums = prefix_sums([0.0, 1.0, 0.0, 1.0])
    assert fluctuation(sums, 4, 4) == pytest.approx(sqrt(0.2))


def test_a_straight_profile_has_no_fluctuation() -> None:
    sums = prefix_sums([3.0 * k + 1.0 for k in range(8)])
    assert fluctuation(sums, 8, 4) == pytest.approx(0.0, abs=1e-9)


def test_the_exponent_is_the_slope_in_log_log() -> None:
    sizes = [4, 8, 16]
    assert scaling_exponent(sizes, [2.0 * size**0.75 for size in sizes]) == pytest.approx(0.75)
    # F(n) = 3 n^1.2: log F = log 3 + 1.2 log n, whatever the base of the logarithm.
    assert scaling_exponent(sizes, [3.0 * size**1.2 for size in sizes]) == pytest.approx(1.2)
    assert scaling_exponent(sizes, [1.0, 0.0, 2.0]) is None


def test_white_noise_has_alpha1_near_one_half_and_brownian_noise_near_one_and_a_half() -> None:
    white = noisy_rr(2000)
    assert dfa_alpha1(white) == pytest.approx(0.5, abs=0.12)
    brownian, level = [], 800.0
    for step in noisy_rr(2000, 0.0, 2.0):
        level += step
        brownian.append(level)
    assert dfa_alpha1(brownian) == pytest.approx(1.5, abs=0.15)
    assert dfa_alpha1([800.0] * 100) is None and dfa_alpha1(white[:20]) is None


def test_artefacts_are_impossible_or_far_from_the_neighbours() -> None:
    beats = [800.0] * 10 + [1600.0] + [800.0] * 5 + [400.0, 400.0] + [800.0] * 5 + [200.0]
    flagged = [index for index, flag in enumerate(artefact_flags(beats)) if flag]
    assert flagged == [10, 16, 17, 23]
    assert not any(artefact_flags([800.0, 840.0, 780.0, 810.0]))


def test_windows_of_two_minutes_every_half_minute() -> None:
    assert window_starts_s(300.0) == [0.0, 30.0, 60.0, 90.0, 120.0, 150.0, 180.0]
    assert window_starts_s(100.0) == []
    beats = noisy_rr(400, 600.0, 15.0)
    windows = dfa_windows(beats)
    assert len(windows) == len(window_starts_s(sum(beats) / 1000))
    first = windows[0]
    assert first.middle_s == 60.0 and first.artefact_share == 0.0
    assert first.hr_bpm == pytest.approx(100.0, abs=1.0) and first.alpha1 is not None


def test_a_window_with_too_many_artefacts_gets_no_alpha1() -> None:
    beats = noisy_rr(330, 800.0, 15.0)
    for index in range(0, 140, 10):
        beats[index] = 1600.0  # 14 missed beats in the first two minutes: about 10 %
    windows = dfa_windows(beats)
    assert windows[0].alpha1 is None and windows[0].artefact_share > 0.05
    assert windows[-1].alpha1 is not None and windows[-1].artefact_share == 0.0


def falling_windows(heart_rates: range) -> list[DfaWindow]:
    """alpha1 = 1.0 - 0.01 x (HR - 120): 1.0 at 120 bpm, 0.75 at 145 bpm, 0.5 at 170 bpm."""
    return [
        DfaWindow(index * 30.0, float(hr), 1.0 - 0.01 * (hr - 120), 0.0)
        for index, hr in enumerate(heart_rates)
    ]


def test_hrvt1_is_where_the_line_crosses_three_quarters() -> None:
    assert hrvt1_bpm(falling_windows(range(120, 171, 5))) == pytest.approx(145.0)
    assert hrvt1_bpm(falling_windows(range(110, 141, 5))) is None  # never below 0.75
    assert hrvt1_bpm(falling_windows(range(135, 156, 5))) is None  # two below: too few
    assert line_crossing([120.0, 130.0, 140.0], [0.6, 0.7, 0.8], 0.75) is None  # rising


def test_time_per_alpha1_zone() -> None:
    windows = [DfaWindow(0.0, 120.0, value, 0.0) for value in (1.0, 0.8, 0.75, 0.6, 0.4)]
    assert zone_times_s(windows) == (60, 60, 30)


def test_the_summary_counts_what_was_left_out() -> None:
    windows = [*falling_windows(range(120, 171, 5)), DfaWindow(400.0, 130.0, None, 0.5)]
    summary = dfa_summary(windows)
    assert (summary.window_count, summary.skipped_count) == (11, 1)
    assert summary.alpha1_median == pytest.approx(0.75)
    assert summary.hrvt1_bpm == pytest.approx(145.0)
    assert summary.artefact_share == pytest.approx(0.5 / 12)
    assert summary.zone_times_s == (150, 180, 0)
    assert summary.unstable_count == 0  # 0.75 and 0.5 belong to the middle zone
    assert dfa_summary([]).alpha1_median is None


def test_a_window_whose_heart_rate_changes_more_than_ten_bpm_gets_no_alpha1() -> None:
    # 66 s at 600 ms (100 bpm), then 65 s at 500 ms (120 bpm): one window, +20 bpm.
    (window,) = dfa_windows(noisy_rr(110, 600.0, 10.0) + noisy_rr(130, 500.0, 10.0))
    assert window.hr_change_bpm == pytest.approx(20.0, abs=1.5)
    assert window.is_unstable and window.alpha1 is None and window.artefact_share == 0.0
    (steady,) = dfa_windows(noisy_rr(220, 600.0, 10.0))
    assert abs(steady.hr_change_bpm) < 2.0 and steady.alpha1 is not None


def test_the_summary_counts_windows_lost_only_to_an_unstable_heart_rate() -> None:
    unstable = DfaWindow(0.0, 130.0, None, 0.0, hr_change_bpm=-15.0)
    both = DfaWindow(30.0, 130.0, None, 0.2, hr_change_bpm=15.0)  # artefacts as well
    summary = dfa_summary([unstable, both, DfaWindow(60.0, 130.0, 0.9, 0.0, 2.0)])
    assert (summary.window_count, summary.skipped_count, summary.unstable_count) == (1, 2, 1)


def test_personal_levels_move_hrvt1_the_fit_range_and_the_zones() -> None:
    # Levels 0.9 and 0.6: the fit uses 0.6 <= alpha1 <= 1.2, i.e. HR 120..160 (9 windows),
    # 3 at or above 0.9 (120, 125, 130); alpha1 = 1.0 - 0.01 (HR - 120) is 0.9 at HR 130.
    levels = Alpha1Levels(aerobic=0.9, anaerobic=0.6)
    assert levels.fit_max == pytest.approx(1.2)
    windows = falling_windows(range(120, 171, 5))
    assert hrvt1_bpm(windows, levels) == pytest.approx(130.0)
    # above 0.9: 1.0 and 0.95; below 0.6: 0.55 and 0.5; the other 7 in between.
    assert zone_times_s(windows, levels) == (60, 210, 60)
    assert dfa_summary(windows, levels).hrvt1_bpm == pytest.approx(130.0)
