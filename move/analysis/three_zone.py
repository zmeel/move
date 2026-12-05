"""Intensity distribution in three zones: low, threshold and high (SPEC section 8.2).

The five heart rate zones are grouped as in Seiler (2010), Int J Sports Physiol Perform
5:276-291: zones 1-2 (and below) are low, zone 3 is threshold, zones 4-5 are high. Whether
the distribution is polarized follows the polarization index of Treff et al. (2019),
Front Physiol 10:707: PI = log10(Z1 / Z2 x Z3 x 100), with the zones as fractions.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import log10

LOW_ZONES = slice(0, 3)  # below zone 1, zone 1, zone 2
THRESHOLD_ZONE = 3
HIGH_ZONES = slice(4, 6)
MIN_ZONE_FRACTION = 0.01  # Treff et al.: an empty zone 2 counts as 1 % to keep PI finite
POLARIZED_INDEX = 2.0

POLARIZED = "polarized"
PYRAMIDAL = "pyramidal"
THRESHOLD = "threshold"
HIGH_INTENSITY = "high_intensity"
NO_DATA = "no_data"


@dataclass(frozen=True)
class ThreeZones:
    """Share of time in the low, threshold and high zone (adds up to 1)."""

    low: float
    threshold: float
    high: float


def three_zones(time_in_zones_s: Sequence[float]) -> ThreeZones | None:
    """Group six zone times (index 0 = below zone 1) into three shares; None without time."""
    total = sum(time_in_zones_s)
    if total <= 0:
        return None
    low = sum(time_in_zones_s[LOW_ZONES]) / total
    high = sum(time_in_zones_s[HIGH_ZONES]) / total
    return ThreeZones(low, time_in_zones_s[THRESHOLD_ZONE] / total, high)


def polarization_index(zones: ThreeZones) -> float | None:
    """PI = log10(Z1 / Z2 x Z3 x 100) (Treff et al., 2019); None without high-intensity time."""
    if zones.high <= 0 or zones.low <= 0:
        return None
    return log10(zones.low / max(zones.threshold, MIN_ZONE_FRACTION) * zones.high * 100)


def classify_distribution(zones: ThreeZones | None) -> str:
    """polarized (Z1 > Z3 > Z2, PI > 2), pyramidal (Z1 > Z2 > Z3), threshold or high_intensity."""
    if zones is None:
        return NO_DATA
    if zones.threshold >= max(zones.low, zones.high):
        return THRESHOLD
    if zones.high > zones.low:
        return HIGH_INTENSITY
    index = polarization_index(zones)
    if zones.high > zones.threshold and index is not None and index > POLARIZED_INDEX:
        return POLARIZED
    return PYRAMIDAL
