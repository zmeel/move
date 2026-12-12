"""Reading BRouter's answers and refusals (no network: respx or plain data)."""

import httpx
import pytest
import respx

from move.routing.brouter import (
    UNREACHABLE,
    BrouterError,
    brouter_client,
    fetch_route,
    parse_route,
    route_parameters,
)

URL = "https://brouter.test/brouter"


MESSAGE_HEADER = ["Longitude", "Latitude", "Elevation", "Distance", "CostPerKm", "WayTags"]


def message(lon: float, lat: float, length_m: int, tags: str) -> list[str]:
    """One row of BRouter's messages: a block of road ending at (lon, lat)."""
    return [str(round(lon * 1e6)), str(round(lat * 1e6)), "0", str(length_m), "1000", tags]


def geojson(
    coordinates: list[list[float]], length_m: int = 900, messages: list | None = None
) -> dict:
    """A BRouter answer with format=geojson, cut down to what Move reads."""
    properties = {"track-length": str(length_m), "filtered ascend": "12"}
    if messages is not None:
        properties["messages"] = [MESSAGE_HEADER, *messages]
    feature = {
        "type": "Feature",
        "properties": properties,
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }
    return {"type": "FeatureCollection", "features": [feature]}


def test_the_points_go_as_lon_lat_pairs_with_the_profile() -> None:
    parameters = route_parameters([(4.005, 50.0), (4.01, 50.003)], "trekking")
    assert parameters == {
        "lonlats": "4.005000,50.000000|4.010000,50.003000",
        "profile": "trekking",
        "alternativeidx": "0",
        "format": "geojson",
    }


def test_a_route_has_elevations_and_zero_where_brouter_has_none() -> None:
    route = parse_route(geojson([[4.0, 50.0, 12.5], [4.01, 50.0]], 716))
    assert route.coordinates == [(4.0, 50.0, 12.5), (4.01, 50.0, 0.0)]
    assert route.length_m == 716.0
    with pytest.raises(BrouterError):
        parse_route({"features": []})


@respx.mock
def test_refusals_are_told_in_dutch() -> None:
    route = respx.get(URL)
    answers = [
        (httpx.Response(400, text="from-position not mapped in existing datafile"), "te ver"),
        (httpx.Response(500, text="operation killed by thread-priority-watchdog"), "geen route"),
        (httpx.ConnectError("no network"), UNREACHABLE),
    ]
    with brouter_client() as http:
        for answer, words in answers:
            route.mock(side_effect=[answer])
            with pytest.raises(BrouterError, match=words):
                fetch_route(http, URL, "trekking", [(4.0, 50.0), (4.01, 50.0)])


def test_the_roads_come_with_their_tags_and_lengths() -> None:
    rows = [message(4.01, 50.0, 716, "highway=track surface=gravel reversedirection=yes")]
    route = parse_route(geojson([[4.0, 50.0], [4.01, 50.0]], 716, rows))
    part = route.way_parts[0]
    assert (part.end_lon_e6, part.end_lat_e6, part.length_m) == (4010000, 50000000, 716.0)
    assert part.tags == {"highway": "track", "surface": "gravel", "reversedirection": "yes"}


def test_a_route_without_readable_roads_is_still_a_route() -> None:
    no_rows = parse_route(geojson([[4.0, 50.0], [4.01, 50.0]]))
    broken = parse_route(geojson([[4.0, 50.0], [4.01, 50.0]], messages=[["4010000", "x"]]))
    assert no_rows.way_parts == [] and broken.way_parts == []
