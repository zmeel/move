"""The plain objects that the FIT parser produces and the cleaning steps work on."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Sample:
    """One moment in a workout, in SI units. Missing values are None."""

    ts: datetime
    lat: float | None = None
    lon: float | None = None
    elevation_m: float | None = None
    hr: int | None = None
    speed_ms: float | None = None
    cadence: int | None = None
    power_w: int | None = None
    distance_m: float | None = None
    vertical_speed_ms: float | None = None
    temperature_c: float | None = None
    ddfa: float | None = None


@dataclass
class Lap:
    """A lap or interval as the watch recorded it."""

    start_time: datetime
    duration_s: float
    distance_m: float | None = None
    avg_hr: int | None = None
    max_hr: int | None = None
    avg_speed_ms: float | None = None
    ascent_m: float | None = None


@dataclass
class ParsedFit:
    """Everything Move takes from one FIT file."""

    sport: str | None = None
    sub_sport: str | None = None
    device_name: str | None = None
    samples: list[Sample] = field(default_factory=list)
    laps: list[Lap] = field(default_factory=list)
    rr_intervals_ms: list[float] = field(default_factory=list)
    # Suunto ZoneSense: the heart rates of the aerobic and anaerobic threshold (session message).
    aerobic_threshold_bpm: float | None = None
    anaerobic_threshold_bpm: float | None = None
