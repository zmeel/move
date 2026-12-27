"""SQL for evenly spaced points along a route, used to measure which part of it lies in a zone.

ST_LineInterpolatePoints on a geography is exact but slow on the ellipsoid, and on the sphere
(use_spheroid false) PostGIS 3.5 returns nonsense on a stretch that runs exactly north or south.
For many workouts at once the points are placed on a flat map instead: longitudes are narrowed
by the cosine of the latitude at the start of the route, so a metre counts the same in every
direction (an error of about 2% per 100 km further north), and widened again afterwards.
"""


def samples_along(line: str, step: str) -> str:
    """SQL for a multipoint with a point after every step (a fraction of the length) of the line;
    both are SQL expressions, the line a 2D geometry in degrees."""
    narrowing = f"cos(radians(ST_Y(ST_StartPoint({line}))))"
    flat_line = f"ST_Scale({line}, {narrowing}, 1)"
    return f"ST_Scale(ST_LineInterpolatePoints({flat_line}, {step}), 1 / {narrowing}, 1)"
