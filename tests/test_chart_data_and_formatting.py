"""Chart downsampling and the formatting of values in the UI."""

from datetime import timedelta

import pytest

from move.web.chart_data import bucket_bounds, chart_series
from move.web.formatting import distance_km_text, duration_text, pace_text, speed_kmh_text
from tests.fit_fixtures import FIXTURE_START


def test_buckets_cover_every_sample_once() -> None:
    assert bucket_bounds(10, 4) == [(0, 2), (2, 5), (5, 7), (7, 10)]
    assert bucket_bounds(3, 1000) == [(0, 1), (1, 2), (2, 3)]
    assert bucket_bounds(0) == []


def test_series_are_averaged_and_empty_series_left_out() -> None:
    timestamps = [FIXTURE_START + timedelta(seconds=second) for second in range(4)]
    series = {"hr_bpm": [100, None, 120, 124], "power_w": [None] * 4}
    result = chart_series(timestamps, series, max_points=2)
    assert result == {"elapsed_s": [0.5, 2.5], "hr_bpm": [100.0, 122.0]}


@pytest.mark.parametrize(
    ("seconds", "text"), [(59.6, "1:00"), (754, "12:34"), (3600, "1:00:00"), (None, "–")]
)
def test_duration_text(seconds, text) -> None:
    assert duration_text(seconds) == text


def test_distance_speed_and_pace_in_dutch_notation() -> None:
    assert distance_km_text(7854) == "7,85 km"
    assert speed_kmh_text(1.5) == "5,4 km/u"  # 1.5 x 3.6
    assert pace_text(1.5) == "11:07 /km"  # 1000 / 1.5 = 666.7 s
    assert distance_km_text(None) == "–" and speed_kmh_text(0) == "–"
