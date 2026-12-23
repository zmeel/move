"""The elevation profile as JSON for the chart (plan_profile.js): the points of a route along its
distance, and the profile of one route on its own.
"""

from move.planning.profile import profile_days

COORDINATE_DECIMALS = 5  # about 1 m
ELEVATION_DECIMALS = 1


def profile_series(points: list, start_m: float) -> list[list[float]]:
    """[distance from the start of the plan in m, elevation in m, lat, lon] per point."""
    return [
        [round(start_m + point.distance_m), round(point.elevation_m, ELEVATION_DECIMALS),
         round(point.lat, COORDINATE_DECIMALS), round(point.lon, COORDINATE_DECIMALS)]
        for point in points
    ]  # fmt: skip


def one_route_profile(about: dict, points: list, distance_m: float) -> dict:
    """The profile of a single route from 0 km; about: its id, name and colour. No points when
    the route has no real elevations."""
    route_id = about["id"]
    part = profile_days([(route_id, distance_m)], {route_id: points})[0]
    series = profile_series(part.points, 0.0)
    return {"days": [{**about, "start_m": 0, "end_m": round(distance_m), "points": series}]}
