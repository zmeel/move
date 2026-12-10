"""Performance measures of one workout: efficiency, aerobic decoupling, speed and power (8.5-8.6).

Pure: the caller passes the (gap-filled) samples. Standing still does not count.
"""

from move.analysis import performance, smoothing
from move.analysis.heart_rate_zones import sample_durations_s
from move.analysis.intensity_source import HEART_RATE
from move.analysis.records import POWER_WINDOWS_S
from move.analysis.speed_model import flat_walking_speed_ms
from move.analysis.workout_intensity import Intensity, WorkoutSeries

MOVING_SPEED_MS = 0.5  # slower than this counts as standing still for average speeds and power


def speed_coverage(series: WorkoutSeries) -> float:
    """Share of samples with a speed."""
    if not series.speeds_ms:
        return 0.0
    return sum(speed is not None for speed in series.speeds_ms) / len(series.speeds_ms)


def moving_mean(values: list[float | None], speeds_ms: list[float | None]) -> float | None:
    """Mean of the values on samples where the athlete moves."""
    moving = [
        value
        for value, speed in zip(values, speeds_ms, strict=True)
        if value is not None and (speed or 0) >= MOVING_SPEED_MS
    ]
    return sum(moving) / len(moving) if moving else None


def flat_speed(series: WorkoutSeries) -> float | None:
    """Mean grade-corrected walking speed while moving (SPEC 8.5), smoothed over 30 s."""
    speeds = smoothing.rolling_mean(series.timestamps, series.speeds_ms)
    grades = smoothing.rolling_grades(series.timestamps, series.distances_m, series.elevations_m)
    flat = [
        None if speed is None else flat_walking_speed_ms(speed, grades[index])
        for index, speed in enumerate(speeds)
    ]
    return moving_mean(flat, speeds)


def best_powers(series: WorkoutSeries) -> dict[int, float]:
    """Best mean measured power over 5, 20 and 60 minutes, where the workout is long enough."""
    if all(power is None for power in series.powers_w):
        return {}
    durations_s = sample_durations_s(series.timestamps)
    best = {
        window: performance.best_average_power_w(series.powers_w, durations_s, window)
        for window in POWER_WINDOWS_S
    }
    return {window: power for window, power in best.items() if power is not None}


def moving_durations_s(series: WorkoutSeries) -> list[float]:
    """Duration of each sample, 0 while standing still; all count without any speed."""
    durations_s = sample_durations_s(series.timestamps)
    if all(speed is None for speed in series.speeds_ms):
        return durations_s
    return [
        duration_s if (speed or 0) >= MOVING_SPEED_MS else 0.0
        for duration_s, speed in zip(durations_s, series.speeds_ms, strict=True)
    ]


def heart_rate_efficiency(series: WorkoutSeries) -> tuple[float | None, float | None]:
    """Efficiency factor and aerobic decoupling while moving, on power if present, else speed."""
    has_power = any(power is not None for power in series.powers_w)
    outputs = series.powers_w if has_power else series.speeds_ms
    durations_s = moving_durations_s(series)
    efficiency = performance.efficiency_factor(outputs, series.heart_rates_bpm, durations_s)
    return efficiency, performance.aerobic_decoupling_pct(
        outputs, series.heart_rates_bpm, durations_s
    )


def efficiency_measures(series: WorkoutSeries, source: str) -> dict:
    """Efficiency factor and decoupling; only for workouts with measured heart rate."""
    if source != HEART_RATE:
        return {}
    efficiency, decoupling = heart_rate_efficiency(series)
    return {"efficiency_factor": efficiency, "decoupling_pct": decoupling}


def speed_and_power_measures(series: WorkoutSeries, sport_code: str, intensity: Intensity) -> dict:
    """Grade-corrected walking speed, modelled cycling power and best measured power."""
    has_speed = speed_coverage(series) > 0
    estimated = intensity.estimated_power_w
    return {
        "flat_speed_ms": flat_speed(series) if sport_code == "walking" and has_speed else None,
        "estimated_power_w": moving_mean(estimated, list(series.speeds_ms)) if estimated else None,
        "best_power_w": best_powers(series),
    }
