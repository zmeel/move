"""Plans: which ones a viewer may see, creating, sharing, renaming and deleting.

A viewer is given as `user_id`; None is the admin from .env. The owner always sees a plan,
users through plan_members, and the admin only plans of their own or shared with them.
"""

from sqlalchemy import ColumnElement, delete, exists, or_, select
from sqlalchemy.orm import Session

from move.db.models import Plan, PlanMember


def visible_to(user_id: int | None) -> ColumnElement[bool]:
    """The condition under which a plan is visible to the viewer."""
    if user_id is None:
        return or_(Plan.owner_user_id.is_(None), Plan.shared_with_admin)
    is_member = exists().where(PlanMember.plan_id == Plan.id, PlanMember.user_id == user_id)
    return or_(Plan.owner_user_id == user_id, is_member)


def visible_plans(session: Session, user_id: int | None) -> list[Plan]:
    """Every plan the viewer may see, by name."""
    query = select(Plan).where(visible_to(user_id)).order_by(Plan.name, Plan.id)
    return list(session.scalars(query))


def visible_plan(session: Session, plan_id: int, user_id: int | None) -> Plan | None:
    """The plan if the viewer may see it, else None."""
    query = select(Plan).where(Plan.id == plan_id, visible_to(user_id))
    return session.scalar(query)


def create_plan(session: Session, name: str, owner_user_id: int | None) -> Plan:
    """Add an empty plan owned by the viewer."""
    plan = Plan(name=name, owner_user_id=owner_user_id)
    session.add(plan)
    session.flush()
    return plan


def member_ids(session: Session, plan_id: int) -> set[int]:
    """The users a plan is shared with."""
    query = select(PlanMember.user_id).where(PlanMember.plan_id == plan_id)
    return set(session.scalars(query))


def set_sharing(session: Session, plan: Plan, user_ids: set[int], with_admin: bool) -> None:
    """Share the plan with exactly these users (never the owner) and, or not, the admin."""
    session.execute(delete(PlanMember).where(PlanMember.plan_id == plan.id))
    for user_id in sorted(user_ids - {plan.owner_user_id}):
        session.add(PlanMember(plan_id=plan.id, user_id=user_id))
    plan.shared_with_admin = with_admin and plan.owner_user_id is not None
    session.flush()
