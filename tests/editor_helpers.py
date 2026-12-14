"""Helpers for tests of the route editor: its URLs, the route being edited and route ends."""

import math
from collections.abc import Callable
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.planning.route_draft import WorkingRoute, concept_of, working_route
from move.planning.route_subject import RouteSubject
from tests.test_brouter import geojson, message
from tests.test_surface_lookup import two_day_plan, with_known_surface


def first_day(session: Session) -> tuple[int, int]:
    """A plan with two days whose surface is known; the ids of the plan and its first day.

    Day 1 runs east along latitude 50 from 4.00 to 4.02: gravel to 4.01, then asphalt."""
    plan = two_day_plan(session)
    first, _ = with_known_surface(session, plan)
    return plan.id, first


def editor(plan_id: int, day_id: int, action: str = "") -> str:
    """The URL of the route editor of a day, or of one of its actions."""
    return f"/plans/{plan_id}/days/{day_id}/editor" + (f"/{action}" if action else "")


def working(session: Session, day_id: int) -> WorkingRoute:
    """The route the editor shows for the day, read anew."""
    session.expire_all()
    subject = RouteSubject(session.get(PlanDay, day_id))
    return working_route(session, subject, concept_of(session, subject))


def ends(session: Session, route: object) -> tuple[float, float]:
    """The longitude of the first and the last point of a route."""
    query = select(func.ST_X(func.ST_StartPoint(route)), func.ST_X(func.ST_EndPoint(route)))
    start, end = session.execute(query).one()
    return round(start, 4), round(end, 4)


def surface_classes(route: WorkingRoute) -> list[str] | None:
    """The surface of each stretch of the route, None if not known."""
    return None if route.surfaces is None else [stretch.surface for stretch in route.surfaces]


def lonlats_sent(request: httpx.Request) -> list[tuple[float, float]]:
    """The (lon, lat) points a request to BRouter asked for."""
    raw = parse_qs(urlparse(str(request.url)).query)["lonlats"][0]
    return [tuple(float(part) for part in point.split(",")) for point in raw.split("|")]


def nearest_index(line: list[list[float]], point: tuple[float, float]) -> int:
    """The index of the point of the line nearest to (lon, lat)."""
    return min(range(len(line)), key=lambda at: math.dist(line[at][:2], point))


def brouter_along(line: list[list[float]], roads: list | None = None) -> Callable:
    """A BRouter stand-in (respx side effect) that answers each request with the part of the
    line between the first and last point asked for, and the roads ending on that part."""

    def answer(request: httpx.Request) -> httpx.Response:
        sent = lonlats_sent(request)
        first, last = nearest_index(line, sent[0]), nearest_index(line, sent[-1])
        part = line[first : last + 1]
        ends = [point[:2] for point in part[1:]]
        own = None if roads is None else [row for row in roads if road_end(row) in ends]
        return httpx.Response(200, json=geojson(part, messages=own))

    return answer


def road_end(row: list[str]) -> list[float]:
    """Where a row of BRouter's messages ends, as [lon, lat]."""
    return [int(row[0]) / 1e6, int(row[1]) / 1e6]


def brouter_direct(tags: str = "highway=track surface=gravel") -> Callable:
    """A BRouter stand-in (respx side effect) that goes from the first point asked for to the
    last over a bend halfway, climbing 20 m, on one road with these tags."""

    def answer(request: httpx.Request) -> httpx.Response:
        (lon_a, lat_a), *_, (lon_b, lat_b) = lonlats_sent(request)
        bend = [(lon_a + lon_b) / 2, (lat_a + lat_b) / 2 + 0.001, 30.0]
        line = [[lon_a, lat_a, 10.0], bend, [lon_b, lat_b, 20.0]]
        return httpx.Response(200, json=geojson(line, messages=[message(lon_b, lat_b, 900, tags)]))

    return answer


def profiles_sent(route: object) -> list[str]:
    """The profile of every request a respx route answered, in order."""
    return [parse_qs(urlparse(str(call.request.url)).query)["profile"][0] for call in route.calls]
