"""Cleaning (SPEC 8.8) with hand-calculated expected values."""

from datetime import timedelta

import pytest

from move.cleaning.clean import clean_samples, heart_rate_coverage
from move.cleaning.gps import haversine_distance_m, max_speed_ms_for
from move.cleaning.heart_rate import (
    interpolate_heart_rate_gaps,
    remove_implausible_heart_rates,
    upper_heart_rate_limit,
)
from move.importer.fit_types import Sample
from tests.fit_fixtures import FIXTURE_START, at_second, parsed_fixture


def test_haversine_of_one_thousandth_degree_latitude() -> None:
    # 2 * pi * 6371008.8 m / 360 = 111195.08 m per degree, so 0.001 degree = 111.195 m
    assert haversine_distance_m(52.0, 3.0, 52.001, 3.0) == pytest.approx(111.195, abs=0.001)


def test_sport_limits_follow_the_spec() -> None:
    assert max_speed_ms_for("walking") == 4.0
    assert max_speed_ms_for("cycling") == 25.0
    assert max_speed_ms_for("other") == 25.0


def test_gps_spike_in_the_walk_is_removed() -> None:
    cleaned, report = clean_samples(parsed_fixture("walking").samples, "walking")
    assert report.gps_points_removed == 1
    assert cleaned[21].lat is None and cleaned[21].lon is None
    assert cleaned[19].lat is not None and cleaned[23].lat is not None


def test_heart_rate_artefacts_are_removed_and_short_gaps_filled() -> None:
    cleaned, report = clean_samples(parsed_fixture("indoor_cycling").samples, "indoor_cycling")
    assert report.hr_values_removed == 2  # 250 bpm at 10 s, the jump to 180 bpm at 20 s
    assert report.hr_values_interpolated == 6  # 10 s, 20 s and the gap 25-28 s
    assert cleaned[10].hr == 121  # halfway 120 (9 s) and 121 (11 s), rounded half up
    assert cleaned[20].hr == 122  # halfway 121 (19 s) and 122 (21 s)
    assert [sample.hr for sample in cleaned[25:29]] == [122, 122, 122, 122]
    assert heart_rate_coverage(cleaned) == 1.0


def test_cleaning_leaves_the_input_unchanged() -> None:
    samples = parsed_fixture("indoor_cycling").samples
    clean_samples(samples, "indoor_cycling")
    assert samples[10].hr == 250


def test_gap_longer_than_ten_seconds_is_not_filled() -> None:
    samples = [Sample(ts=FIXTURE_START + timedelta(seconds=second)) for second in range(13)]
    samples[0].hr, samples[12].hr = 100, 112
    assert interpolate_heart_rate_gaps(samples) == 0
    samples[11].hr = 111  # now the gap is 11 s: still too long
    assert interpolate_heart_rate_gaps(samples) == 0
    samples[10].hr = 110  # 0 -> 10 s is exactly 10 s: filled with 101 ... 109
    assert interpolate_heart_rate_gaps(samples) == 9
    assert samples[5].hr == 105


def test_heart_rate_coverage_is_the_share_of_samples_with_a_value() -> None:
    samples = [Sample(ts=at_second(second)) for second in range(3)]
    samples[0].hr = samples[2].hr = 100
    assert heart_rate_coverage(samples) == pytest.approx(2 / 3)
    assert heart_rate_coverage([]) is None


def test_upper_limit_is_profile_hr_max_plus_ten_but_at_most_230() -> None:
    assert upper_heart_rate_limit(185) == 195
    assert upper_heart_rate_limit(225) == 230
    assert upper_heart_rate_limit(None) == 230


def test_heart_rates_above_hr_max_plus_ten_are_removed() -> None:
    samples = [Sample(ts=at_second(i), hr=hr) for i, hr in enumerate([150, 190, 191, 25])]
    assert remove_implausible_heart_rates(samples, hr_max=180) == 2  # 191 (> 190) and 25
    assert [sample.hr for sample in samples] == [150, 190, None, None]
