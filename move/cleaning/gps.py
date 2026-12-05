"""Remove GPS spikes: single positions that the athlete could not have reached and left.

A position is a spike when both the speed needed to reach it from the previous position
and the speed needed to go on to the next position exceed what is realistic for the sport
(SPEC section 8.8). Longer stretches of GPS drift are not detected by this rule.
"""

import math

from move.importer.fit_types import Sample

WALKING_MAX_SPEED_MS = 4.0
CYCLING_MAX_SPEED_MS = 25.0
# Other sports (running, hiking, paddling ...): only remove clearly impossible jumps.
DEFAULT_MAX_SPEED_MS = 25.0
MAX_SPEED_MS_BY_SPORT = {"walking": WALKING_MAX_SPEED_MS, "cycling": CYCLING_MAX_SPEED_MS}
EARTH_RADIUS_M = 6_371_008.8  # mean Earth radius (IUGG)


def max_speed_ms_for(sport_code: str) -> float:
    """Return the highest realistic speed for a Move sport code."""
    return MAX_SPEED_MS_BY_SPORT.get(sport_code, DEFAULT_MAX_SPEED_MS)


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two points in degrees (haversine formula).

    d = 2 R asin(sqrt(sin^2(dphi/2) + cos(phi1) cos(phi2) sin^2(dlambda/2))), R = 6371 km.
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    half_dphi = math.radians(lat2 - lat1) / 2
    half_dlambda = math.radians(lon2 - lon1) / 2
    a = math.sin(half_dphi) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(half_dlambda) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def implied_speed_ms(start: Sample, end: Sample) -> float:
    """Speed needed to move between two positioned samples; infinite without time between."""
    duration_s = abs((end.ts - start.ts).total_seconds())
    if duration_s == 0:
        return math.inf
    return haversine_distance_m(start.lat, start.lon, end.lat, end.lon) / duration_s


def is_spike(previous: Sample, current: Sample, following: Sample, max_speed_ms: float) -> bool:
    """True when reaching `current` and leaving it both need an unrealistic speed."""
    return (
        implied_speed_ms(previous, current) > max_speed_ms
        and implied_speed_ms(current, following) > max_speed_ms
    )


def remove_gps_spikes(samples: list[Sample], max_speed_ms: float) -> int:
    """Clear lat/lon of every spike in the given samples; return how many were removed."""
    positioned = [sample for sample in samples if sample.lat is not None]
    spikes = [
        positioned[index]
        for index in range(1, len(positioned) - 1)
        if is_spike(positioned[index - 1], positioned[index], positioned[index + 1], max_speed_ms)
    ]
    for spike in spikes:
        spike.lat = spike.lon = None
    return len(spikes)
