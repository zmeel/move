"""The Street View switch: on the plan and day maps, not in the route editor."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from tests.test_surface_lookup import two_day_plan
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
SCRIPT = "js/plan_street_view.js"


def test_the_switch_is_on_the_plan_and_day_maps_only(session: Session) -> None:
    plan_id = two_day_plan(session).id
    client = admin_client(session)
    day_url = f"/plans/{plan_id}/days/{day_rows(session, plan_id)[0].id}"
    assert SCRIPT in client.get(f"/plans/{plan_id}").text
    assert SCRIPT in client.get(day_url).text
    assert SCRIPT not in client.get(f"{day_url}/editor").text
