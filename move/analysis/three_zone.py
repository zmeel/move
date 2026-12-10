"""Intensity distribution in three zones: low, threshold and high (SPEC section 8.2).

The zones of Seiler (2010), Int J Sports Physiol Perform 5:276-291, on heart rate: low below
the first ventilatory threshold (about 82 % HRmax), threshold between the two thresholds, high
above the second (about 87 % HRmax). They do not follow the five zones of the settings, whose
limits (Edwards: 80 and 90 % HRmax) lie elsewhere. Whether the distribution is polarized
follows the polarization index of Treff et al. (2019), Front Physiol 10:707:
PI = log10(Z1 / Z2 x Z3 x 100), with the zones as fractions.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import log10

from move.analysis.heart_rate_zones import time_in_zones_s

# Lower limit of the threshold zone, of the high zone, and HRmax (above it: still high).
SEILER_LIMITS_PCT = (82.0, 87.0, 100.0)
MIN_ZONE_FRACTION = 0.01  # Treff et al.: an empty zone 2 counts as 1 % to keep PI finite
POLARIZED_INDEX = 2.0

POLARIZED = "polarized"
PYRAMIDAL = "pyramidal"
THRESHOLD = "threshold"
HIGH_INTENSITY = "high_intensity"
MIXED = "mixed"  # mostly low, more high than threshold, but PI <= 2: not polarized
NO_DATA = "no_data"


@dataclass(frozen=True)
class ThreeZones:
    """Share of time in the low, threshold and high zone (adds up to 1)."""

    low: float
    threshold: float
    high: float


def seiler_zone_times(
    hr_max_pct: Sequence[float | None], durations_s: Sequence[float]
) -> list[int] | None:
    """Seconds low (< 82 %), threshold (82-87 %) and high (>= 87 % HRmax); None without data."""
    if all(level is None for level in hr_max_pct):
        return None
    return [
        round(seconds) for seconds in time_in_zones_s(hr_max_pct, durations_s, SEILER_LIMITS_PCT)
    ]


def three_zones(seiler_times_s: Sequence[float]) -> ThreeZones | None:
    """Turn the seconds low, threshold and high into shares; None without time."""
    total = sum(seiler_times_s)
    if total <= 0:
        return None
    low, threshold, high = (seconds / total for seconds in seiler_times_s)
    return ThreeZones(low, threshold, high)


def polarization_index(zones: ThreeZones) -> float | None:
    """PI = log10(Z1 / Z2 x Z3 x 100) (Treff et al., 2019); None without high-intensity time."""
    if zones.high <= 0 or zones.low <= 0:
        return None
    return log10(zones.low / max(zones.threshold, MIN_ZONE_FRACTION) * zones.high * 100)


def classify_distribution(zones: ThreeZones | None) -> str:
    """polarized (Z1 > Z3 > Z2, PI > 2), mixed (Z1 > Z3 > Z2, PI <= 2), pyramidal
    (Z1 > Z2 >= Z3), threshold (Z2 largest) or high_intensity (Z3 > Z1)."""
    if zones is None:
        return NO_DATA
    if zones.threshold >= max(zones.low, zones.high):
        return THRESHOLD
    if zones.high > zones.low:
        return HIGH_INTENSITY
    if zones.threshold >= zones.high:
        return PYRAMIDAL
    index = polarization_index(zones)
    return POLARIZED if index is not None and index > POLARIZED_INDEX else MIXED
