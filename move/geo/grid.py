"""Grid sizes for the heatmap and line simplification, derived from the map zoom.

Leaflet shows OpenStreetMap tiles in Web Mercator (EPSG:3857) with 256-pixel tiles.
One pixel covers EQUATOR_PIXEL_SIZE_M / 2**zoom Mercator metres; on the ground that is
multiplied by cos(latitude). Source: OpenStreetMap wiki, "Zoom levels", and Microsoft,
"Bing Maps Tile System" (ground resolution formula).
"""

from math import cos, radians

WEB_MERCATOR_SRID = 3857
EQUATOR_PIXEL_SIZE_M = 156_543.033_92  # Earth circumference (40 075 016.686 m) / 256 pixels
MIN_CELL_SIZE_M = 10.0  # SPEC section 9: a grid of about 10 m
# Leaflet.heat merges points per (radius + blur) / 2 = 9 pixels; cells of 10 pixels keep one
# point per merge cell, so the colour shows exactly the number of workouts in that cell.
HEAT_CELL_PIXELS = 10
MIN_ZOOM = 0
MAX_ZOOM = 18


def clamp_zoom(zoom: int) -> int:
    """Keep the zoom within what OpenStreetMap tiles offer (0 to 18)."""
    return min(max(zoom, MIN_ZOOM), MAX_ZOOM)


def mercator_pixel_size(zoom: int) -> float:
    """Size of one screen pixel in Web Mercator units: 156 543.034 / 2**zoom."""
    return EQUATOR_PIXEL_SIZE_M / 2 ** clamp_zoom(zoom)


def ground_pixel_size_m(zoom: int, latitude_deg: float) -> float:
    """Real-world size of one screen pixel: 156 543.034 * cos(latitude) / 2**zoom (Bing Maps)."""
    return mercator_pixel_size(zoom) * cos(radians(latitude_deg))


def heat_cell_size_m(zoom: int, latitude_deg: float) -> float:
    """Heatmap cell on the ground: 10 pixels, but never smaller than 10 m."""
    return max(MIN_CELL_SIZE_M, HEAT_CELL_PIXELS * ground_pixel_size_m(zoom, latitude_deg))


def mercator_grid_size(cell_size_m: float, latitude_deg: float) -> float:
    """The same cell in Web Mercator units: Mercator stretches distances by 1 / cos(latitude)."""
    return cell_size_m / cos(radians(latitude_deg))
