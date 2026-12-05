"""Efficiency factor, aerobic decoupling and best average power (SPEC 8.5 and 8.6)."""

from collections.abc import Sequence

MIN_DECOUPLING_DURATION_S = 30 * 60  # SPEC 8.5: only workouts longer than 30 minutes
PERCENT = 100.0


def efficiency_factor(
    outputs: Sequence[float | None], heart_rates_bpm: Sequence[float | None]
) -> float | None:
    """EF = mean output (speed in m/s or power in W) / mean heart rate, over samples with both.

    Source: Allen & Coggan (2019), Training and Racing with a Power Meter, 3rd ed., ch. 7.
    """
    pairs = [
        (output, hr)
        for output, hr in zip(outputs, heart_rates_bpm, strict=True)
        if output is not None and hr
    ]
    if not pairs:
        return None
    mean_output = sum(output for output, _ in pairs) / len(pairs)
    return mean_output / (sum(hr for _, hr in pairs) / len(pairs))


def half_index(durations_s: Sequence[float]) -> int:
    """Index of the first sample of the second half of the elapsed time."""
    half_s, elapsed_s = sum(durations_s) / 2, 0.0
    for index, duration_s in enumerate(durations_s):
        if elapsed_s >= half_s:
            return index
        elapsed_s += duration_s
    return len(durations_s)


def aerobic_decoupling_pct(
    outputs: Sequence[float | None],
    heart_rates_bpm: Sequence[float | None],
    durations_s: Sequence[float],
) -> float | None:
    """Pa:Hr = (EF first half - EF second half) / EF first half x 100; below 5 % is good.

    Only for workouts over 30 minutes. Source: Friel (2016), The Triathlete's Training Bible,
    4th ed.; TrainingPeaks, "Aerobic decoupling".
    """
    if sum(durations_s) <= MIN_DECOUPLING_DURATION_S:
        return None
    middle = half_index(durations_s)
    first = efficiency_factor(outputs[:middle], heart_rates_bpm[:middle])
    second = efficiency_factor(outputs[middle:], heart_rates_bpm[middle:])
    if not first or second is None:
        return None
    return (first - second) / first * PERCENT


def best_average_power_w(
    powers_w: Sequence[float | None], durations_s: Sequence[float], window_s: float
) -> float | None:
    """Highest mean power over any stretch of window_s seconds; None if the workout is shorter.

    Mean power = energy / time, with each sample's power held for its duration. Gaps without
    power count as 0 W. Source: Allen & Coggan (2019), mean maximal power.
    """
    energy_j, time_s, start, best = 0.0, 0.0, 0, None
    for power_w, duration_s in zip(powers_w, durations_s, strict=True):
        energy_j += (power_w or 0.0) * duration_s
        time_s += duration_s
        while time_s - durations_s[start] >= window_s:
            energy_j -= (powers_w[start] or 0.0) * durations_s[start]
            time_s -= durations_s[start]
            start += 1
        if time_s >= window_s:
            best = max(best or 0.0, energy_j / time_s)
    return best
