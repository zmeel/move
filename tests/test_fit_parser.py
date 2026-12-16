"""FIT parsing on the synthetic fixtures; expected values follow from the generator script."""

import pytest

from move.importer.fit_parser import (
    FitParseError,
    parse_fit,
    plausible_or_none,
    read_thresholds,
    semicircles_to_degrees,
)
from tests.fit_fixtures import at_second, fit_bytes, parsed_fixture

WALKING_SPEED_MS = 1.5
METRES_PER_DEGREE_LAT = 111_195.0


def test_semicircles_become_degrees() -> None:
    assert semicircles_to_degrees(2**30) == pytest.approx(90.0)
    assert semicircles_to_degrees(None) is None


def test_walking_has_gps_every_two_seconds_and_no_heart_rate() -> None:
    parsed = parsed_fixture("walking")
    assert (parsed.sport, parsed.device_name) == ("walking", "Suunto Vertical")
    assert len(parsed.samples) == 60  # 61 records, two share the 30th second
    assert sum(1 for sample in parsed.samples if sample.lat is not None) == 30
    assert all(sample.hr is None for sample in parsed.samples)
    first_fix = parsed.samples[1]
    assert first_fix.ts == at_second(1)
    assert first_fix.lat == pytest.approx(52.0 + WALKING_SPEED_MS / METRES_PER_DEGREE_LAT, abs=1e-6)
    assert first_fix.lon == pytest.approx(3.0, abs=1e-6)


def test_samples_with_the_same_time_are_merged_keeping_the_first_values() -> None:
    sample = parsed_fixture("walking").samples[30]
    assert sample.ts == at_second(30)
    assert sample.temperature_c == 15  # the duplicate record says 16
    assert sample.elevation_m == pytest.approx(13.0)
    assert sample.distance_m == pytest.approx(45.0)


def test_indoor_cycling_keeps_heart_rate_ddfa_laps_and_rr_intervals() -> None:
    parsed = parsed_fixture("indoor_cycling")
    assert (parsed.sport, parsed.sub_sport) == ("cycling", "indoor_cycling")
    assert parsed.samples[10].hr == 250  # artefacts are removed later, by the cleaning
    assert parsed.samples[25].hr is None
    assert parsed.samples[0].ddfa == pytest.approx(0.75)
    assert [(lap.duration_s, lap.avg_hr) for lap in parsed.laps] == [(20.0, 121), (20.0, 123)]
    assert parsed.laps[1].start_time == at_second(20)
    assert parsed.rr_intervals_ms == [500.0, 500.0, 510.0, 490.0, 500.0]


def test_suunto_zonesense_thresholds_come_from_the_session() -> None:
    parsed = parsed_fixture("indoor_cycling")
    assert (parsed.aerobic_threshold_bpm, parsed.anaerobic_threshold_bpm) == (138.5, 162.0)
    assert parsed_fixture("walking").aerobic_threshold_bpm is None
    assert read_thresholds(fit_bytes("indoor_cycling")) == (138.5, 162.0)


def test_old_swim_has_a_session_but_no_samples() -> None:
    parsed = parsed_fixture("swim_without_records")
    assert (parsed.sport, parsed.device_name) == ("swimming", "Suunto Ambit2 S")
    assert parsed.samples == []


def test_bytes_that_are_not_fit_raise_a_parse_error() -> None:
    with pytest.raises(FitParseError):
        parse_fit(b"<html>not a FIT file</html>")


def test_impossible_power_and_cadence_are_dropped() -> None:
    assert plausible_or_none("power_w", 65_535) is None  # FIT 'no value', above SMALLINT too
    assert plausible_or_none("power_w", 2_400) == 2_400
    assert plausible_or_none("cadence", 300) is None
    assert plausible_or_none("speed_ms", 400.0) == 400.0  # no limit for other fields here
