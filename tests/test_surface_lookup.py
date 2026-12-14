"""Looking up the surface of plan routes: Overpass mocked with respx, matching in PostGIS."""

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import parse_qs

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay, PlanDaySurface
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_surfaces import store_stretches
from move.db.queries.plans import create_plan
from move.osm.overpass import OverpassServer, overpass_client
from move.osm.road_fetch import BUSY_RETRY_WAIT_S
from move.osm.surface_lookup import RunResult, look_up_pending_surfaces
from move.planning.day_edits import join_with_next, split_day
from move.planning.import_gpx import import_files
from tests.archive_helpers import JOINING, SPLITTING
from tests.gpx_helpers import TWO_DAYS
from tests.test_overpass_slots import FREE, STATUS_URL
from tests.test_overpass_slots import URL as OVERPASS_URL

pytestmark = pytest.mark.integration
# Day 1 runs east along latitude 50 from 4.00 to 4.02: gravel to 4.01, then asphalt. A road
# crosses at 4.005 (the middle of one piece); it must not break the gravel stretch.
WAYS = [
    ({"highway": "track", "surface": "gravel"}, [(4.0, 50.00001), (4.01, 50.00001)]),
    ({"highway": "tertiary", "surface": "asphalt"}, [(4.01, 50.0), (4.02, 50.0)]),
    ({"highway": "residential"}, [(4.005, 49.999), (4.005, 50.001)]),
]


def overpass_answer() -> dict:
    """An Overpass JSON answer with the ways above."""
    elements = [
        {"type": "way", "id": index, "tags": tags,
         "geometry": [{"lat": lat, "lon": lon} for lon, lat in line]}
        for index, (tags, line) in enumerate(WAYS)
    ]  # fmt: skip
    return {"version": 0.6, "elements": elements}


def two_day_plan(session: Session) -> Plan:
    """A plan whose two days wait for their surface."""
    plan = create_plan(session, "Ondergrond", None)
    import_files(session, plan.id, [("reis.gpx", TWO_DAYS)], "admin")
    return plan


def shared(session: Session):
    """A session factory that hands out the test's own session (rolled back afterwards)."""

    @contextmanager
    def factory() -> Iterator[Session]:
        yield session

    return factory


def look_up(session: Session, pauses: list[float], stop: bool = False) -> RunResult:
    """One run of the lookup against the mocked server (slots free), in the test's session."""
    respx.get(STATUS_URL).mock(return_value=httpx.Response(200, text=FREE))
    with overpass_client() as http:
        server = OverpassServer(http, OVERPASS_URL, pauses.append)
        return look_up_pending_surfaces(shared(session), server, lambda: stop)


def surfaces_of(session: Session, day_id: int) -> list[tuple]:
    """The stored stretches of a day, in order."""
    query = select(PlanDaySurface).where(PlanDaySurface.day_id == day_id)
    rows = session.scalars(query.order_by(PlanDaySurface.start_fraction))
    return [(row.start_fraction, row.end_fraction, row.surface, row.osm_surface) for row in rows]


@respx.mock
def test_the_route_gets_the_surface_of_the_roads_it_follows(session: Session) -> None:
    plan = two_day_plan(session)
    roads = respx.post(OVERPASS_URL).mock(return_value=httpx.Response(200, json=overpass_answer()))
    pauses: list[float] = []
    run = look_up(session, pauses)
    first, second = day_rows(session, plan.id)
    assert (run, pauses) == (RunResult(2), [])  # the server had a slot free each time
    first_query = parse_qs(roads.calls[0].request.content.decode())["data"][0]
    assert "50.000000,4.000000" not in first_query  # the first 200 m may lie at home
    assert surfaces_of(session, first.id) == [
        (0.0, 0.5, "gravel", "gravel"),
        (0.5, 1.0, "paved", "asphalt"),
    ]
    assert surfaces_of(session, second.id)[-1][2:] == ("unknown", None)
    assert session.get(PlanDay, first.id).surface_status == "done"


@respx.mock
def test_a_busy_server_ends_the_run_without_counting_it_against_the_day(
    session: Session,
) -> None:
    plan = two_day_plan(session)
    respx.post(OVERPASS_URL).mock(return_value=httpx.Response(429))
    pauses: list[float] = []
    run = look_up(session, pauses)
    first = session.get(PlanDay, day_rows(session, plan.id)[0].id)
    session.refresh(first)
    assert (run.tried, run.busy.busy, pauses) == (1, True, [BUSY_RETRY_WAIT_S] * 2)
    assert (first.surface_status, first.surface_attempts) == ("pending", 0)


def test_a_route_that_changed_meanwhile_is_not_stored(session: Session) -> None:
    plan = two_day_plan(session)
    day_id = day_rows(session, plan.id)[0].id
    assert store_stretches(session, day_id, "a hash of an older route", []) is False
    assert session.get(PlanDay, day_id).surface_status == "pending"


def with_known_surface(session: Session, plan: Plan) -> tuple[int, int]:
    """Day 1 gravel then asphalt, day 2 one unknown stretch, both looked up."""
    first, second = (row.id for row in day_rows(session, plan.id))
    stretches = {
        first: [(0.0, 0.5, "gravel", "gravel"), (0.5, 1.0, "paved", "asphalt")],
        second: [(0.0, 1.0, "unknown", None)],
    }
    for day_id, rows in stretches.items():
        for start, end, surface, osm in rows:
            session.add(PlanDaySurface(day_id=day_id, start_fraction=start, end_fraction=end,
                                       surface=surface, osm_surface=osm))  # fmt: skip
        session.get(PlanDay, day_id).surface_status = "done"
    session.flush()
    return first, second


def test_splitting_and_joining_carry_the_surface_along(session: Session) -> None:
    plan = two_day_plan(session)
    first, second = with_known_surface(session, plan)
    # Day 1 is 0.02 degree long and day 2 0.01: day 1 has two thirds of the joined route.
    join_with_next(session, session.get(PlanDay, first), JOINING)
    joined = [
        (round(start, 4), round(end, 4), surface)
        for start, end, surface, _ in surfaces_of(session, first)
    ]
    assert joined == [(0.0, 0.3333, "gravel"), (0.3333, 0.6667, "paved"), (0.6667, 1.0, "unknown")]
    new_day = split_day(
        session, session.get(PlanDay, first), (50.0, 4.005), SPLITTING
    )  # a quarter of day 1
    assert [row[:3] for row in surfaces_of(session, first)] == [(0.0, 1.0, "gravel")]
    after = [
        (round(start, 4), round(end, 4), surface)
        for start, end, surface, _ in surfaces_of(session, new_day.id)
    ]
    assert after == [(0.0, 0.2, "gravel"), (0.2, 0.6, "paved"), (0.6, 1.0, "unknown")]
    assert new_day.surface_status == "done"


def test_joining_a_day_not_looked_up_looks_up_the_whole_day_again(session: Session) -> None:
    plan = two_day_plan(session)
    first, second = with_known_surface(session, plan)
    session.get(PlanDay, second).surface_status = "pending"
    join_with_next(session, session.get(PlanDay, first), JOINING)
    assert surfaces_of(session, first) == []
    assert session.get(PlanDay, first).surface_status == "pending"
