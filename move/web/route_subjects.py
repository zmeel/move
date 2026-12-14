"""Which route a request of the route editor is about: the day's own route, or one of its
alternatives when the URL has /alternatives/{alternative_id}; and who may change it.

A route is changed only by its owner or by the plan's owner; everyone else who may see the plan
makes a copy (an alternative of their own). Waypoints, notes and workouts stay open to all.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from move.db.models import Plan, PlanDay
from move.db.queries.plan_alternatives import day_alternative
from move.planning.route_subject import RouteSubject
from move.web.dependencies import DatabaseSession
from move.web.plan_access import (
    HTTP_FORBIDDEN,
    HTTP_NOT_FOUND,
    DayOfPlan,
    OnPlan,
    PlanRequest,
    is_owner,
)
from move.web.viewer import Viewer

DAY_PREFIX = "/plans/{plan_id}/days/{day_id}"
ALTERNATIVE_PREFIX = DAY_PREFIX + "/alternatives/{alternative_id}"
ROUTE_PREFIXES = (DAY_PREFIX, ALTERNATIVE_PREFIX)  # the editor is mounted under both
NOT_YOURS = "Dit is niet jouw route. Maak een kopie om hem te bewerken."
NOT_YOURS_DAY = "Alleen wie de route van deze dag heeft gemaakt, of de maker van de tocht, mag dit."


def route_subject(request: Request, session: DatabaseSession, day: DayOfPlan) -> RouteSubject:
    """Dependency: the day's route, or the alternative in the URL (404 if the day has none)."""
    raw_id = request.path_params.get("alternative_id")
    if raw_id is None:
        return RouteSubject(day)
    alternative = day_alternative(session, day.id, int(raw_id)) if raw_id.isdecimal() else None
    if alternative is None:
        raise HTTPException(HTTP_NOT_FOUND, "Dit alternatief bestaat niet.")
    return RouteSubject(day, alternative)


RouteOfDay = Annotated[RouteSubject, Depends(route_subject)]


def maybe_route_subject(
    request: Request, session: DatabaseSession, day: DayOfPlan
) -> RouteSubject | None:
    """Dependency: as route_subject, but None for an alternative that is gone (a page, not 404)."""
    try:
        return route_subject(request, session, day)
    except HTTPException:
        return None


MaybeRouteOfDay = Annotated[RouteSubject | None, Depends(maybe_route_subject)]


def may_change(plan: Plan, viewer: Viewer, owner_id: int | None) -> bool:
    """The owner of the route (None: the admin) or of the plan may change it."""
    return owner_id == viewer.user_id or is_owner(plan, viewer)


def may_change_route(on: PlanRequest, owner_id: int | None) -> bool:
    """may_change for the viewer of this request."""
    return may_change(on.plan, on.viewer, owner_id)


def changeable_route(on: OnPlan, subject: RouteOfDay) -> RouteSubject:
    """Dependency: the route if the viewer may change it, else 403 with the advice to copy it."""
    if not may_change_route(on, subject.owner_id):
        raise HTTPException(HTTP_FORBIDDEN, NOT_YOURS)
    return subject


EditableRoute = Annotated[RouteSubject, Depends(changeable_route)]


def changeable_day(on: OnPlan, day: DayOfPlan) -> PlanDay:
    """Dependency: the day, if the viewer may change its route (split, join, delete)."""
    if not may_change_route(on, day.route_owner_id):
        raise HTTPException(HTTP_FORBIDDEN, NOT_YOURS_DAY)
    return day


OwnedDay = Annotated[PlanDay, Depends(changeable_day)]


def editor_url(subject: RouteSubject) -> str:
    """The route editor of the day's route or of the alternative."""
    day = subject.day
    base = f"/plans/{day.plan_id}/days/{day.id}"
    if subject.alternative is not None:
        base += f"/alternatives/{subject.alternative.id}"
    return base + "/editor"
