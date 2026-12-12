"""Change a stretch of a plan day's route (Route wijzigen on its map), turn the route around,
or undo the last change.

The new route is asked from BRouter again, as the preview was: nothing the page sends but the
places is stored. Everyone who may see the plan may do this.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from move.db.queries.plan_day_edits import lock_day
from move.planning.day_edits import DayEditError
from move.planning.reroute import (
    apply_reroute,
    plan_reroute,
    reverse_day,
    summarize,
    undo_reroute,
)
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_page import km_text
from move.web.plan_reroute_forms import brouter_fetch, parse_reroute
from move.web.routes.plan_items import to_day
from move.web.viewer import current_viewer

router = APIRouter(
    prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


@router.post("/days/{day_id}/route")
def change_stretch(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Replace the stretch between two places of the route by BRouter's route through others."""
    wanted = parse_reroute(form)
    try:
        if wanted is None:
            raise DayEditError("Kies het begin en het eind van het stuk op de route.")
        lock_day(on.session, day)
        with brouter_fetch() as fetch:
            reroute = plan_reroute(on.session, day, wanted, fetch)
    except DayEditError as error:
        flash(on.request, str(error), "error")
        return to_day(on.plan.id, day.id)
    summary = summarize(on.session, day, reroute)
    apply_reroute(on.session, day, reroute)
    on.session.commit()
    change = f"{km_text(summary.new_m)} in plaats van {km_text(summary.old_m)}"
    flash(on.request, f"Route gewijzigd: dit stuk is nu {change}.", "success")
    return to_day(on.plan.id, day.id)


@router.post("/days/{day_id}/route/reverse")
def reverse_route(on: OnPlan, day: DayOfPlan) -> Response:
    """Turn the day's route around: its end becomes its start."""
    reverse_day(on.session, day)
    on.session.commit()
    flash(on.request, "De route is omgedraaid: hij begint nu bij het oude eind.", "success")
    return to_day(on.plan.id, day.id)


@router.post("/days/{day_id}/route/undo")
def undo_change(on: OnPlan, day: DayOfPlan) -> Response:
    """Put back the route from before the last change of a stretch."""
    if undo_reroute(on.session, day):
        on.session.commit()
        flash(on.request, "De laatste routewijziging is ongedaan gemaakt.", "success")
    else:
        flash(on.request, "Er is geen routewijziging om ongedaan te maken.", "error")
    return to_day(on.plan.id, day.id)
