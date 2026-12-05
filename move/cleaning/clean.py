"""Apply all cleaning steps to the samples of one workout and report what changed."""

from dataclasses import asdict, dataclass, replace

from move.cleaning.gps import max_speed_ms_for, remove_gps_spikes
from move.cleaning.heart_rate import (
    interpolate_heart_rate_gaps,
    remove_heart_rate_jumps,
    remove_implausible_heart_rates,
)
from move.importer.fit_types import Sample


@dataclass(frozen=True)
class CleaningReport:
    """How many values the cleaning removed or filled in; stored per workout."""

    gps_points_removed: int = 0
    hr_values_removed: int = 0
    hr_values_interpolated: int = 0

    def as_dict(self) -> dict[str, int]:
        """Return the report as a dictionary for the database."""
        return asdict(self)


def clean_samples(samples: list[Sample], sport_code: str) -> tuple[list[Sample], CleaningReport]:
    """Return cleaned copies of the samples and a report; the input stays unchanged."""
    cleaned = [replace(sample) for sample in samples]
    gps_removed = remove_gps_spikes(cleaned, max_speed_ms_for(sport_code))
    hr_removed = remove_implausible_heart_rates(cleaned) + remove_heart_rate_jumps(cleaned)
    hr_filled = interpolate_heart_rate_gaps(cleaned)
    return cleaned, CleaningReport(gps_removed, hr_removed, hr_filled)


def heart_rate_coverage(samples: list[Sample]) -> float | None:
    """Share of samples with a heart rate (0-1), or None without samples."""
    if not samples:
        return None
    return sum(1 for sample in samples if sample.hr is not None) / len(samples)
