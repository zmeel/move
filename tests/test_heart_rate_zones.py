"""Heart rate zones and HRmax selection, with hand-calculated expected values."""

from datetime import timedelta

import pytest

from move.analysis.heart_rate_zones import (
    sample_durations_s,
    time_in_zones_s,
    zone_index,
    zone_limits_from_hr_max,
    zone_limits_karvonen,
)
from move.analysis.hr_max import HrMax, resolve_hr_max
from tests.fit_fixtures import FIXTURE_START

LIMITS_180 = [90.0, 108.0, 126.0, 144.0, 162.0, 180.0]  # 50 ... 100 % of 180 bpm


def test_limits_as_share_of_hr_max() -> None:
    assert zone_limits_from_hr_max(180) == pytest.approx(LIMITS_180)


def test_karvonen_limits_use_the_heart_rate_reserve() -> None:
    # reserve 180 - 60 = 120 bpm; 50 % -> 60 + 60 = 120 bpm, 90 % -> 60 + 108 = 168 bpm
    limits = zone_limits_karvonen(180, 60)
    assert limits[0] == pytest.approx(120.0) and limits[4] == pytest.approx(168.0)


@pytest.mark.parametrize(
    ("heart_rate", "zone"), [(80, 0), (90, 1), (107.9, 1), (108, 2), (161, 4), (170, 5), (195, 5)]
)
def test_zone_index_includes_the_lower_limit(heart_rate, zone) -> None:
    assert zone_index(heart_rate, LIMITS_180) == zone


def test_durations_run_to_the_next_sample_and_skip_pauses() -> None:
    seconds = [0, 1, 3, 63]  # intervals 1, 2, 60: median 2 s, so 60 s is a pause
    timestamps = [FIXTURE_START + timedelta(seconds=second) for second in seconds]
    assert sample_durations_s(timestamps) == [1.0, 2.0, 2.0, 0.0]
    assert sample_durations_s([]) == []


def test_a_watch_that_records_every_minute_keeps_its_minutes() -> None:
    seconds = [0, 60, 120, 180, 600]  # median interval 60 s: gaps up to 120 s count fully
    timestamps = [FIXTURE_START + timedelta(seconds=second) for second in seconds]
    assert sample_durations_s(timestamps) == [60.0, 60.0, 60.0, 60.0, 0.0]  # 420 s: a pause


def test_time_in_zones_adds_durations_and_skips_missing_heart_rates() -> None:
    heart_rates = [80, 100, None, 130, 130, 185]
    durations = [1.0, 2.0, 5.0, 1.0, 1.0, 1.0]
    assert time_in_zones_s(heart_rates, durations, LIMITS_180) == [1.0, 2.0, 0.0, 2.0, 0.0, 1.0]


def test_hr_max_comes_from_profile_then_suunto_then_tanaka() -> None:
    assert resolve_hr_max(190, 182, 1974, 2024) == HrMax(190, "profile")
    assert resolve_hr_max(None, 182, 1974, 2024) == HrMax(182, "suunto")
    assert resolve_hr_max(None, None, 1974, 2024) == HrMax(173, "tanaka")  # 208 - 0.7 x 50
    assert resolve_hr_max(None, None, None, 2024) is None
