"""Runs of the surface lookup: refused queries, a back-up waiting, storing, the far north."""

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries import plan_surfaces as queries
from move.db.queries.plans import create_plan
from move.osm.surface_lookup import MAX_ATTEMPTS, RunResult
from move.planning.import_gpx import import_files
from move.planning.surfaces import SurfaceStretch
from tests.gpx_helpers import gpx_file, track_xml
from tests.test_surface_lookup import OVERPASS_URL, look_up, surfaces_of, two_day_plan

pytestmark = pytest.mark.integration


def days_of(session: Session, plan_id: int) -> list[PlanDay]:
    """The plan's days, read anew."""
    query = select(PlanDay).where(PlanDay.plan_id == plan_id).order_by(PlanDay.position)
    days = list(session.scalars(query))
    for day in days:
        session.refresh(day)
    return days


@respx.mock
def test_a_refused_query_counts_against_the_day_and_the_run_goes_on(session: Session) -> None:
    plan = two_day_plan(session)
    respx.post(OVERPASS_URL).mock(return_value=httpx.Response(400))
    assert look_up(session, []) == RunResult(2)
    assert [day.surface_attempts for day in days_of(session, plan.id)] == [1, 1]
    for _ in range(MAX_ATTEMPTS - 1):
        look_up(session, [])
    assert [day.surface_status for day in days_of(session, plan.id)] == ["failed", "failed"]
    assert look_up(session, []) == RunResult(0)  # given up: no more requests


@respx.mock
def test_a_back_up_waiting_to_be_restored_stops_the_run(session: Session) -> None:
    two_day_plan(session)
    route = respx.post(OVERPASS_URL)
    assert look_up(session, [], stop=True) == RunResult(0)
    assert route.call_count == 0


def test_stored_stretches_replace_the_old_ones_and_reset_the_attempts(session: Session) -> None:
    plan = two_day_plan(session)
    day = days_of(session, plan.id)[0]
    day.surface_attempts = 3
    route = queries.route_for_lookup(session, day.id, 0.0001, 200.0)
    stretch = SurfaceStretch(0.0, 1.0, "gravel", "gravel")
    assert queries.store_stretches(session, day.id, route.route_hash, [stretch])
    assert queries.store_stretches(session, day.id, route.route_hash, [stretch])
    assert surfaces_of(session, day.id) == [(0.0, 1.0, "gravel", "gravel")]
    assert (day.surface_status, day.surface_attempts) == ("done", 0)


def test_a_road_beside_the_route_is_found_in_the_far_north(session: Session) -> None:
    # At 70 degrees north 0.0004 degree of longitude is 15 m: within the 20 m of a match.
    plan = create_plan(session, "Noordkaap", None)
    track = track_xml("Dag 1", [(70.0, 20.0, None), (70.01, 20.0, None)])
    import_files(session, plan.id, [("noord.gpx", gpx_file(track))], "admin")
    day_id = days_of(session, plan.id)[0].id
    road = [(20.0004, 69.99), (20.0004, 70.02)]
    limits = queries.MatchLimits(max_m=20.0, candidates=10)
    assert queries.nearest_ways(session, day_id, 4, [road], limits) == [0, 0, 0, 0]
