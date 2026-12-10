"""Elevations of a planned route: fill the gaps, so every point of the line has a Z value."""


def filled_elevations(elevations_m: list[float | None]) -> list[float] | None:
    """Every point's elevation; a gap takes the last known value (leading gaps the first).

    None when the route has no elevation at all.
    """
    known = [elevation_m for elevation_m in elevations_m if elevation_m is not None]
    if not known:
        return None
    filled = []
    last_known_m = known[0]
    for elevation_m in elevations_m:
        if elevation_m is not None:
            last_known_m = elevation_m
        filled.append(last_known_m)
    return filled
