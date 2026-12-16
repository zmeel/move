"""Artefacts in RR intervals (beat-to-beat times): beats that cannot be real, such as a missed or
an extra beat from a strap that loses contact. DFA alpha1 is sensitive to them: a few per cent
already lowers it (Rogers et al. 2021, Sensors 21:821), so they are found and left out first.
"""

from collections.abc import Sequence
from statistics import median

MIN_RR_MS = 250.0  # 240 bpm: faster is not a heart beat
MAX_RR_MS = 2000.0  # 30 bpm: slower is a missed beat or lost contact
MAX_DEVIATION = 0.20  # the 20 % rule (Task Force ESC/NASPE 1996)
NEIGHBOURS = 5  # beats on each side for the local median


def local_median(rr_ms: Sequence[float], index: int) -> float:
    """Median of the beat and its neighbours, NEIGHBOURS on each side where they exist."""
    first = max(0, index - NEIGHBOURS)
    return median(rr_ms[first : index + NEIGHBOURS + 1])


def is_artefact(rr_ms: Sequence[float], index: int) -> bool:
    """A beat outside 250-2000 ms, or more than 20 % from the median of its neighbours.

    The 20 % rule follows the Task Force of the ESC and NASPE (1996), Circulation 93:1043-1065;
    a local median instead of the previous beat keeps one bad beat from marking the next.
    """
    beat_ms = rr_ms[index]
    if not MIN_RR_MS <= beat_ms <= MAX_RR_MS:
        return True
    reference_ms = local_median(rr_ms, index)
    return abs(beat_ms - reference_ms) > MAX_DEVIATION * reference_ms


def artefact_flags(rr_ms: Sequence[float]) -> list[bool]:
    """For every beat whether it is an artefact (is_artefact)."""
    return [is_artefact(rr_ms, index) for index in range(len(rr_ms))]
