"""Show SI values the way people read them: km, km/h, min/km and h:mm:ss (Dutch notation)."""

M_PER_KM = 1000.0
MS_TO_KMH = 3.6
S_PER_MIN = 60
S_PER_HOUR = 3600
EMPTY = "–"


def dutch_decimal(value: float, decimals: int) -> str:
    """Format a number with a decimal comma, e.g. 12,3."""
    return f"{value:.{decimals}f}".replace(".", ",")


def duration_text(duration_s: float | None) -> str:
    """Format a duration as h:mm:ss, or m:ss below one hour."""
    if duration_s is None:
        return EMPTY
    total_s = round(duration_s)
    hours, remainder_s = divmod(total_s, S_PER_HOUR)
    minutes, seconds = divmod(remainder_s, S_PER_MIN)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def distance_km_text(distance_m: float | None) -> str:
    """Format a distance in kilometres with two decimals, e.g. '7,85 km'."""
    return EMPTY if not distance_m else f"{dutch_decimal(distance_m / M_PER_KM, 2)} km"


def km_text(distance_m: float) -> str:
    """A distance in km with one decimal, e.g. '84,3 km'."""
    return f"{dutch_decimal(distance_m / M_PER_KM, 1)} km"


def speed_kmh_text(speed_ms: float | None) -> str:
    """Format a speed in km/h with one decimal, e.g. '5,4 km/u'."""
    return EMPTY if not speed_ms else f"{dutch_decimal(speed_ms * MS_TO_KMH, 1)} km/u"


def pace_text(speed_ms: float | None) -> str:
    """Format a speed as pace in minutes per kilometre, e.g. '11:07 /km'."""
    if not speed_ms:
        return EMPTY
    return f"{duration_text(M_PER_KM / speed_ms)} /km"


def whole_text(value: float | None, unit: str = "") -> str:
    """Format a value rounded to a whole number, with an optional unit."""
    if value is None:
        return EMPTY
    return f"{round(value)} {unit}".strip()


def stages_text(count: int) -> str:
    """' · 114 etappes' for a route joined from several, else empty."""
    return f" · {count} etappes" if count > 1 else ""


def route_numbers_text(distance_m: float, ascent_m: float | None) -> str:
    """'42,3 km · ↑ 512 m', without the climbing when it is not known."""
    climb = "" if ascent_m is None else f" · ↑ {whole_text(ascent_m, 'm')}"
    return km_text(distance_m) + climb
