"""The surface of a road from its OpenStreetMap tags, and stretches of one surface on a route.

Classes: paved (asphalt, concrete), sett (paving stones, cobbles), gravel (gravel, compacted),
unpaved (dirt, ground, grass, sand) and unknown. Without a surface tag a forest track is
estimated from its tracktype, and a main, minor (unclassified) or residential road counts
as paved (the OSM default).
Source: OpenStreetMap wiki, "Key:surface" and "Key:tracktype".
"""

from dataclasses import dataclass

from move.db.models.plan_surfaces import MAX_OSM_SURFACE_LENGTH

SURFACE_BY_TAG = {
    **dict.fromkeys(
        ("asphalt", "concrete", "concrete:plates", "concrete:lanes", "paved", "chipseal",
         "metal", "wood"), "paved"),
    **dict.fromkeys(
        ("paving_stones", "sett", "cobblestone", "unhewn_cobblestone", "bricks"), "sett"),
    **dict.fromkeys(("gravel", "fine_gravel", "compacted", "pebblestone", "shells"), "gravel"),
    **dict.fromkeys(
        ("unpaved", "dirt", "ground", "earth", "soil", "grass", "grass_paver", "sand", "mud",
         "woodchips", "rock"), "unpaved"),
}  # fmt: skip
TRACKTYPE_SURFACE = {
    "grade1": "paved",
    "grade2": "gravel",
    "grade3": "gravel",
    "grade4": "unpaved",
    "grade5": "unpaved",
}
PAVED_ROADS = frozenset(
    ("motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link",
     "primary_link", "secondary_link", "tertiary_link", "unclassified", "residential",
     "living_street")
)  # fmt: skip
UNKNOWN_CLASS = "unknown"
PERCENT = 100
# In the order of the legend on the map: from smooth to rough, unknown last.
SURFACE_LABELS = {
    "paved": "Asfalt / verhard",
    "sett": "Klinkers / kasseien",
    "gravel": "Gravel",
    "unpaved": "Onverhard",
    UNKNOWN_CLASS: "Onbekend",
}


@dataclass(frozen=True)
class WaySurface:
    """The surface class of a road; osm_surface is its surface tag, None when estimated."""

    surface: str
    osm_surface: str | None


UNKNOWN = WaySurface(UNKNOWN_CLASS, None)


@dataclass(frozen=True)
class SurfaceStretch:
    """A part of a route with one surface, between two fractions of the route (0 to 1)."""

    start_fraction: float
    end_fraction: float
    surface: str
    osm_surface: str | None


def classify_way(tags: dict[str, str]) -> WaySurface:
    """The surface of a way from its tags: surface, else tracktype, else the kind of road."""
    tag = tags.get("surface", "").split(";")[0].strip().lower()
    if tag in SURFACE_BY_TAG:
        return WaySurface(SURFACE_BY_TAG[tag], tag[:MAX_OSM_SURFACE_LENGTH])
    if tags.get("tracktype") in TRACKTYPE_SURFACE:
        return WaySurface(TRACKTYPE_SURFACE[tags["tracktype"]], None)
    if tags.get("highway") in PAVED_ROADS:
        return WaySurface("paved", None)
    return UNKNOWN


def smooth_pieces(pieces: list[WaySurface]) -> list[WaySurface]:
    """A single piece between two pieces of one other surface takes theirs.

    Near a crossing a piece of the route can match the crossing road instead of its own.
    """
    smoothed = list(pieces)
    for index in range(1, len(pieces) - 1):
        before, after = pieces[index - 1], pieces[index + 1]
        if before == after != pieces[index]:
            smoothed[index] = before
    return smoothed


def stretches_of(pieces: list[WaySurface]) -> list[SurfaceStretch]:
    """Equal pieces in a row become one stretch; n pieces cover the route in equal parts."""
    count = len(pieces)
    stretches: list[SurfaceStretch] = []
    start = 0
    for index in range(1, count + 1):
        if index == count or pieces[index] != pieces[start]:
            piece = pieces[start]
            stretch = SurfaceStretch(start / count, index / count, piece.surface, piece.osm_surface)
            stretches.append(stretch)
            start = index
    return stretches


def surface_shares(totals_m: dict[str, float]) -> list[tuple[str, int]]:
    """(label, whole percent) per surface on the route, in the order of SURFACE_LABELS."""
    total_m = sum(totals_m.values())
    if total_m <= 0:
        return []
    return [
        (label, round(PERCENT * totals_m[surface] / total_m))
        for surface, label in SURFACE_LABELS.items()
        if totals_m.get(surface, 0) > 0
    ]
