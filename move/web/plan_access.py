"""Who may open a plan (owner and the people it is shared with) and who may manage it."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanDay
from move.db.queries.plan_days import plan_day
from move.db.queries.plans import visible_plan
from move.web.dependencies import DatabaseSession
from move.web.viewer import CurrentViewer, Viewer

HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404


def is_owner(plan: Plan, viewer: Viewer) -> bool:
    """The owner made the plan; for the admin the owner is NULL."""
    return plan.owner_user_id == viewer.user_id


def plan_for_viewer(plan_id: int, session: DatabaseSession, viewer: CurrentViewer) -> Plan:
    """The plan from the URL if the viewer may see it; otherwise 404 (as if not there)."""
    plan = visible_plan(session, plan_id, viewer.user_id)
    if plan is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze planning bestaat niet.")
    return plan


VisiblePlan = Annotated[Plan, Depends(plan_for_viewer)]


def plan_for_owner(plan: VisiblePlan, viewer: CurrentViewer) -> Plan:
    """The plan, if the viewer made it: only the owner shares or deletes a plan."""
    if not is_owner(plan, viewer):
        raise HTTPException(HTTP_FORBIDDEN, "Alleen de maker van de planning mag dit.")
    return plan


OwnedPlan = Annotated[Plan, Depends(plan_for_owner)]


@dataclass(frozen=True)
class PlanRequest:
    """What a plan form handler needs besides the form: request, session, viewer and plan."""

    request: Request
    session: Session
    viewer: Viewer
    plan: Plan


def plan_request(
    request: Request, session: DatabaseSession, viewer: CurrentViewer, plan: VisiblePlan
) -> PlanRequest:
    """Dependency: the request together with the plan the viewer may see."""
    return PlanRequest(request, session, viewer, plan)


OnPlan = Annotated[PlanRequest, Depends(plan_request)]


def day_of(session: DatabaseSession, plan: VisiblePlan, day_id: int) -> PlanDay:
    """Dependency: a day of the plan in the URL, else 404."""
    day = plan_day(session, plan.id, day_id)
    if day is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze dag bestaat niet.")
    return day


DayOfPlan = Annotated[PlanDay, Depends(day_of)]
