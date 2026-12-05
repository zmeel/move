"""Remove heart rate artefacts and fill short gaps (SPEC section 8.8).

Values below 30 or above 230 bpm are not physiological; a change of more than 30 bpm
within one second is a sensor artefact. Gaps of at most 10 s are filled by linear
interpolation between the valid values on either side.
"""

import math

from move.importer.fit_types import Sample

MIN_VALID_HR_BPM = 30
MAX_VALID_HR_BPM = 230
MAX_HR_CHANGE_BPM_PER_S = 30.0
MAX_INTERPOLATION_GAP_S = 10.0


def remove_implausible_heart_rates(samples: list[Sample]) -> int:
    """Clear heart rates outside 30-230 bpm; return how many were removed."""
    removed = 0
    for sample in samples:
        if sample.hr is not None and not MIN_VALID_HR_BPM <= sample.hr <= MAX_VALID_HR_BPM:
            sample.hr = None
            removed += 1
    return removed


def is_heart_rate_jump(previous: Sample, current: Sample) -> bool:
    """True when heart rate changes faster than 30 bpm per second between two samples."""
    duration_s = (current.ts - previous.ts).total_seconds()
    change_bpm = abs(current.hr - previous.hr)
    return duration_s <= 0 or change_bpm / duration_s > MAX_HR_CHANGE_BPM_PER_S


def remove_heart_rate_jumps(samples: list[Sample]) -> int:
    """Clear heart rates that jump away from the last valid value; return how many."""
    previous: Sample | None = None
    removed = 0
    for sample in samples:
        if sample.hr is None:
            continue
        if previous is not None and is_heart_rate_jump(previous, sample):
            sample.hr = None
            removed += 1
        else:
            previous = sample
    return removed


def round_half_up(value: float) -> int:
    """Round to the nearest whole number, halves upwards (120.5 -> 121)."""
    return math.floor(value + 0.5)


def fill_gap(samples: list[Sample], start: int, end: int) -> int:
    """Interpolate heart rate between samples[start] and samples[end] if the gap is short."""
    before, after = samples[start], samples[end]
    gap_s = (after.ts - before.ts).total_seconds()
    if gap_s > MAX_INTERPOLATION_GAP_S:
        return 0
    for sample in samples[start + 1 : end]:
        fraction = (sample.ts - before.ts).total_seconds() / gap_s
        sample.hr = round_half_up(before.hr + fraction * (after.hr - before.hr))
    return end - start - 1


def interpolate_heart_rate_gaps(samples: list[Sample]) -> int:
    """Fill gaps of at most 10 s between valid heart rates; return how many were filled."""
    filled = 0
    previous_index: int | None = None
    for index, sample in enumerate(samples):
        if sample.hr is None:
            continue
        if previous_index is not None and index - previous_index > 1:
            filled += fill_gap(samples, previous_index, index)
        previous_index = index
    return filled
