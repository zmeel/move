"""Correct workouts whose watch clock Sports Tracker stored as if it were UTC.

Suunto Ambit2 watches record their local clock. For workouts without GPS, Sports Tracker
cannot tell the time zone: it reports an offset of 0 and treats the local clock as UTC, so
start time, samples and laps are 1 or 2 hours late (docs/decisions.md, 2026-12-07).
Pure: values in, values out.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from move.importer.fit_types import ParsedFit

LOCAL_CLOCK_DEVICE_PREFIXES = ("Suunto Ambit2",)
UNKNOWN_OFFSET_MIN = 0
S_PER_MIN = 60


def has_position(parsed: ParsedFit) -> bool:
    """True when any sample has a GPS position."""
    return any(sample.lat is not None and sample.lon is not None for sample in parsed.samples)


def needs_clock_fix(parsed: ParsedFit, utc_offset_min: int | None) -> bool:
    """An Ambit2 workout without GPS for which Sports Tracker reports offset 0."""
    device_name = parsed.device_name or ""
    return (
        device_name.startswith(LOCAL_CLOCK_DEVICE_PREFIXES)
        and utc_offset_min == UNKNOWN_OFFSET_MIN
        and not has_position(parsed)
    )


def local_clock_shift(stored_start: datetime, home_zone: ZoneInfo) -> timedelta:
    """The shift from 'local clock read as UTC' to the real UTC time (−1 h or −2 h in NL)."""
    real_start = stored_start.replace(tzinfo=home_zone)  # same clock time, the right zone
    return real_start - stored_start


def offset_min_of(shift: timedelta) -> int:
    """The UTC offset in minutes that belongs to a shift (−2 h gives 120)."""
    return round(-shift.total_seconds() / S_PER_MIN)


def shift_parsed_fit(parsed: ParsedFit, shift: timedelta) -> None:
    """Move every sample and lap by the shift."""
    for sample in parsed.samples:
        sample.ts += shift
    for lap in parsed.laps:
        lap.start_time += shift
