"""The surface of a day split while its lookup waits, and of days joined across a gap."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries.plans import create_plan
from move.planning.day_edits import join_with_next, split_day
from move.planning.import_gpx import import_files
from tests.archive_helpers import JOINING, SPLITTING
from tests.gpx_helpers import DAY_ONE, gpx_file, track_xml
from tests.test_surface_lookup import surfaces_of, two_day_plan, with_known_surface

pytestmark = pytest.mark.integration
# Day 2 starts 0.01 degree east of where day 1 ends: joining draws a line between them.
APART = gpx_file(
    track_xml("Dag 1", DAY_ONE),
    track_xml("Dag 2", [(50.0, 4.03, None), (50.0, 4.04, None)]),
)


def rounded(session: Session, day_id: int) -> list[tuple]:
    """The day's stretches with fractions to four decimals."""
    return [
        (round(start, 4), round(end, 4), surface)
        for start, end, surface, _ in surfaces_of(session, day_id)
    ]


def test_a_day_waiting_for_its_lookup_is_split_with_its_old_stretches(session: Session) -> None:
    plan = two_day_plan(session)
    first, _ = with_known_surface(session, plan)
    session.get(PlanDay, first).surface_status = "pending"  # "Ondergrond opnieuw ophalen"
    new_day = split_day(session, session.get(PlanDay, first), (50.0, 4.005), SPLITTING)
    assert rounded(session, first) == [(0.0, 1.0, "gravel")]
    assert rounded(session, new_day.id) == [(0.0, 0.3333, "gravel"), (0.3333, 1.0, "paved")]
    assert new_day.surface_status == "pending"


def test_joining_days_that_do_not_meet_gives_the_line_between_them_no_surface(
    session: Session,
) -> None:
    plan = create_plan(session, "Uit elkaar", None)
    import_files(session, plan.id, [("reis.gpx", APART)], "admin")
    first, _ = with_known_surface(session, plan)
    join_with_next(session, session.get(PlanDay, first), JOINING)
    # 0.02 degree of day 1, 0.01 between the days, 0.01 of day 2.
    assert rounded(session, first) == [
        (0.0, 0.25, "gravel"),
        (0.25, 0.5, "paved"),
        (0.5, 0.75, "unknown"),
        (0.75, 1.0, "unknown"),
    ]
