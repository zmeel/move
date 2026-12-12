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


def geojson(coordinates: list[list[float]], length_m: int = 900) -> dict:
    """A BRouter answer with format=geojson, cut down to what Move reads."""
    feature = {
        "type": "Feature",
        "properties": {"track-length": str(length_m), "filtered ascend": "12"},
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
