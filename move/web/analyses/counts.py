"""How many workouts have measured, estimated or no intensity (SPEC 8.0: the UI shows this)."""

from collections import Counter
from collections.abc import Iterable

from move.db.queries.analysis_data import AnalysisWorkout

SOURCE_LABELS = {
    "heart_rate": "gemeten hartslag",
    "speed_model": "geschat uit snelheid en helling",
    "met_table": "geschat uit de MET-tabel",
    None: "nog niet berekend",
}


def source_counts(workouts: Iterable[AnalysisWorkout]) -> list[tuple[str, int]]:
    """Number of workouts per intensity source, as (Dutch label, count), in a fixed order."""
    counts = Counter(workout.intensity_source for workout in workouts)
    return [(label, counts[source]) for source, label in SOURCE_LABELS.items() if counts[source]]
