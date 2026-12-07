"""Ambit2 workouts without GPS: the watch clock that Sports Tracker stored as UTC is corrected."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from move.db.models import Workout
from move.importer.fit_types import Lap, ParsedFit, Sample
from move.importer.watch_clock import (
    local_clock_shift,
    needs_clock_fix,
    offset_min_of,
    shift_parsed_fit,
)
from move.importer.workout_import import correct_watch_clock

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
# The class started at 19:40 in Amsterdam; Sports Tracker stored the clock as 19:40 UTC.
SUMMER_STORED = datetime(2020, 9, 1, 19, 40, tzinfo=UTC)
WINTER_STORED = datetime(2020, 12, 3, 19, 40, tzinfo=UTC)


def indoor_fit(device_name: str | None, start: datetime, with_gps: bool = False) -> ParsedFit:
    """Two samples and one lap; with_gps gives the first sample a position."""
    position = {"lat": 52.0, "lon": 5.0} if with_gps else {}
    samples = [Sample(ts=start, **position), Sample(ts=start + timedelta(seconds=1))]
    return ParsedFit(device_name=device_name, samples=samples, laps=[Lap(start, 60.0)])


def test_only_ambit2_without_gps_and_offset_0_needs_the_fix() -> None:
    assert needs_clock_fix(indoor_fit("Suunto Ambit2 S", SUMMER_STORED), 0)
    assert needs_clock_fix(indoor_fit("Suunto Ambit2 R", SUMMER_STORED), 0)
    assert not needs_clock_fix(indoor_fit("Suunto Ambit2 S", SUMMER_STORED, with_gps=True), 0)
    assert not needs_clock_fix(indoor_fit("Suunto Ambit2 S", SUMMER_STORED), 120)
    assert not needs_clock_fix(indoor_fit("Suunto Ambit3 Peak", SUMMER_STORED), 0)
    assert not needs_clock_fix(indoor_fit(None, SUMMER_STORED), 0)


def test_the_shift_is_two_hours_in_summer_and_one_in_winter() -> None:
    assert local_clock_shift(SUMMER_STORED, AMSTERDAM) == timedelta(hours=-2)
    assert local_clock_shift(WINTER_STORED, AMSTERDAM) == timedelta(hours=-1)
    assert offset_min_of(timedelta(hours=-2)) == 120


def test_samples_and_laps_move_with_the_shift() -> None:
    parsed = indoor_fit("Suunto Ambit2 S", SUMMER_STORED)
    shift_parsed_fit(parsed, timedelta(hours=-2))
    assert parsed.samples[0].ts == datetime(2020, 9, 1, 17, 40, tzinfo=UTC)
    assert parsed.laps[0].start_time == datetime(2020, 9, 1, 17, 40, tzinfo=UTC)


def test_an_imported_ambit2_class_starts_at_its_local_clock_time() -> None:
    workout = Workout(start_time=SUMMER_STORED, utc_offset_min=0)
    parsed = indoor_fit("Suunto Ambit2 S", SUMMER_STORED)
    correct_watch_clock(workout, parsed)
    assert workout.start_time.astimezone(AMSTERDAM).strftime("%H:%M") == "19:40"
    assert workout.utc_offset_min == 120
    assert parsed.samples[1].ts == datetime(2020, 9, 1, 17, 40, 1, tzinfo=UTC)


def test_a_workout_with_a_known_offset_stays_as_it_is() -> None:
    workout = Workout(start_time=SUMMER_STORED, utc_offset_min=120)
    correct_watch_clock(workout, indoor_fit("Suunto Ambit2 S", SUMMER_STORED))
    assert workout.start_time == SUMMER_STORED and workout.utc_offset_min == 120
