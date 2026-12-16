"""Read a FIT file into plain Python objects: samples, laps, RR intervals, device, thresholds.

Pure: bytes in, a ParsedFit out. Field names follow the FIT profile; positions arrive in
semicircles and are converted to degrees (degrees = semicircles x 180 / 2^31).
"""

import io
from dataclasses import fields
from datetime import datetime

import fitdecode

from move.importer.fit_types import Lap, ParsedFit, Sample

SEMICIRCLES_TO_DEGREES = 180 / 2**31
# A RR interval of 0xFFFF / 1000 s marks "no value" in FIT; real ones are far shorter.
MAX_VALID_RR_INTERVAL_S = 65.0
MS_PER_S = 1000

# FIT record field -> Sample attribute. The first field with a value wins.
RECORD_FIELDS = {
    "heart_rate": "hr",
    "enhanced_altitude": "elevation_m",
    "altitude": "elevation_m",
    "enhanced_speed": "speed_ms",
    "speed": "speed_ms",
    "cadence": "cadence",
    "power": "power_w",
    "distance": "distance_m",
    "vertical_speed": "vertical_speed_ms",
    "temperature": "temperature_c",
    "ddfa": "ddfa",
}


# Higher values are recording errors (FIT stores power as 0..65535); they also would not fit
# the SMALLINT columns. Elite sprinters reach about 2500 W.
PLAUSIBLE_MAXIMUM = {"hr": 255, "cadence": 255, "power_w": 3000}
# A threshold outside this range is a placeholder (Suunto writes 0 when ZoneSense has none).
THRESHOLD_RANGE_BPM = (40.0, 230.0)


class FitParseError(ValueError):
    """The file is not a readable FIT file."""


def semicircles_to_degrees(value: int | None) -> float | None:
    """Convert a FIT position from semicircles to degrees."""
    return None if value is None else value * SEMICIRCLES_TO_DEGREES


def field_value(frame: fitdecode.FitDataMessage, name: str) -> object | None:
    """Return the value of a field, or None when the message does not have it."""
    return frame.get_value(name, fallback=None) if frame.has_field(name) else None


def first_value(frame: fitdecode.FitDataMessage, names: tuple[str, ...]) -> object | None:
    """Return the value of the first of the named fields that has one."""
    for name in names:
        value = field_value(frame, name)
        if value is not None:
            return value
    return None


def position_of(frame: fitdecode.FitDataMessage) -> tuple[float | None, float | None]:
    """Return (lat, lon) in degrees, or (None, None) unless both are present."""
    lat = semicircles_to_degrees(field_value(frame, "position_lat"))
    lon = semicircles_to_degrees(field_value(frame, "position_long"))
    return (lat, lon) if lat is not None and lon is not None else (None, None)


def sample_from_record(frame: fitdecode.FitDataMessage) -> Sample | None:
    """Turn a FIT record into a Sample; records without a timestamp are skipped."""
    timestamp = field_value(frame, "timestamp")
    if not isinstance(timestamp, datetime):
        return None
    lat, lon = position_of(frame)
    sample = Sample(ts=timestamp, lat=lat, lon=lon)
    for fit_name, attribute in RECORD_FIELDS.items():
        value = field_value(frame, fit_name)
        if value is not None and getattr(sample, attribute) is None:
            setattr(sample, attribute, plausible_or_none(attribute, value))
    return sample


def plausible_or_none(attribute: str, value: object) -> object | None:
    """The value, or None when it lies above what a body or a bike can produce."""
    maximum = PLAUSIBLE_MAXIMUM.get(attribute)
    if maximum is not None and isinstance(value, int | float) and value > maximum:
        return None
    return value


def lap_from_frame(frame: fitdecode.FitDataMessage) -> Lap | None:
    """Turn a FIT lap into a Lap; laps without start or duration are skipped."""
    start_time = field_value(frame, "start_time")
    duration_s = field_value(frame, "total_elapsed_time")
    if start_time is None or duration_s is None:
        return None
    return Lap(
        start_time=start_time,
        duration_s=float(duration_s),
        distance_m=field_value(frame, "total_distance"),
        avg_hr=field_value(frame, "avg_heart_rate"),
        max_hr=field_value(frame, "max_heart_rate"),
        avg_speed_ms=first_value(frame, ("enhanced_avg_speed", "avg_speed")),
        ascent_m=field_value(frame, "total_ascent"),
    )


def rr_intervals_from_hrv(frame: fitdecode.FitDataMessage) -> list[float]:
    """Return the valid RR intervals of an hrv message in milliseconds."""
    times_s = field_value(frame, "time")
    if times_s is None:
        return []
    if not isinstance(times_s, list | tuple):
        times_s = [times_s]
    valid_s = [time_s for time_s in times_s if time_s and 0 < time_s < MAX_VALID_RR_INTERVAL_S]
    return [round(time_s * MS_PER_S, 1) for time_s in valid_s]


def device_name_of(frame: fitdecode.FitDataMessage) -> str | None:
    """Return the watch model from file_id, e.g. 'Suunto Vertical' (never the serial number)."""
    name = field_value(frame, "product_name")
    if name is None:
        return None
    return str(name).strip() or None


def threshold_bpm(frame: fitdecode.FitDataMessage, name: str) -> float | None:
    """A ZoneSense threshold of the session in bpm, or None when absent or implausible."""
    value = field_value(frame, name)
    if not isinstance(value, int | float):
        return None
    low, high = THRESHOLD_RANGE_BPM
    return float(value) if low <= value <= high else None


def add_session(parsed: ParsedFit, frame: fitdecode.FitDataMessage) -> None:
    """Take the sport and Suunto's ZoneSense thresholds from the session message."""
    parsed.sport = optional_text(field_value(frame, "sport"))
    parsed.sub_sport = optional_text(field_value(frame, "sub_sport"))
    parsed.aerobic_threshold_bpm = threshold_bpm(frame, "aerobic_threshold")
    parsed.anaerobic_threshold_bpm = threshold_bpm(frame, "anaerobic_threshold")


def add_frame(parsed: ParsedFit, frame: fitdecode.FitDataMessage) -> None:
    """Add what one FIT message holds to the parse result."""
    if frame.name == "record" and (sample := sample_from_record(frame)) is not None:
        parsed.samples.append(sample)
    elif frame.name == "lap" and (lap := lap_from_frame(frame)) is not None:
        parsed.laps.append(lap)
    elif frame.name == "hrv":
        parsed.rr_intervals_ms.extend(rr_intervals_from_hrv(frame))
    elif frame.name == "session":
        add_session(parsed, frame)
    elif frame.name == "file_id":
        parsed.device_name = device_name_of(frame)


def optional_text(value: object | None) -> str | None:
    """Return the value as text, or None."""
    return None if value is None else str(value)


def fill_missing_values(target: Sample, source: Sample) -> None:
    """Copy the values that target lacks from source (both describe the same second)."""
    for item in fields(Sample):
        if getattr(target, item.name) is None:
            setattr(target, item.name, getattr(source, item.name))


def merge_samples_with_equal_time(samples: list[Sample]) -> list[Sample]:
    """Sort samples by time and merge samples with the same timestamp into one."""
    merged: dict[datetime, Sample] = {}
    for sample in sorted(samples, key=lambda item: item.ts):
        if sample.ts in merged:
            fill_missing_values(merged[sample.ts], sample)
        else:
            merged[sample.ts] = sample
    return list(merged.values())


def read_data_frames(content: bytes) -> list[fitdecode.FitDataMessage]:
    """Return all data messages of a FIT file."""
    try:
        with fitdecode.FitReader(io.BytesIO(content)) as reader:
            return [frame for frame in reader if frame.frame_type == fitdecode.FIT_FRAME_DATA]
    except fitdecode.FitError as error:
        raise FitParseError(f"Not a readable FIT file: {error}") from error


def parse_fit(content: bytes) -> ParsedFit:
    """Parse a FIT file: samples sorted by time and unique per second, laps, RR intervals."""
    parsed = ParsedFit()
    for frame in read_data_frames(content):
        add_frame(parsed, frame)
    parsed.samples = merge_samples_with_equal_time(parsed.samples)
    return parsed


def read_thresholds(content: bytes) -> tuple[float | None, float | None]:
    """Only Suunto's ZoneSense thresholds (aerobic, anaerobic) in bpm from a FIT file."""
    parsed = ParsedFit()
    for frame in read_data_frames(content):
        if frame.name == "session":
            add_session(parsed, frame)
    return parsed.aerobic_threshold_bpm, parsed.anaerobic_threshold_bpm
