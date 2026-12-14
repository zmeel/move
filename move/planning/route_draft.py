"""The concept of the route editor: changes to a route as steps that can be undone and done
again, kept apart until they are saved (or thrown away). The route is a day's own route or one
of its alternatives (route_subject.py); each has its own concept and versions.

The working route is the newest draft step, or the route itself when there is none. The first
change of a concept keeps the route as a saved version, so every route it had can be put back.
Saving makes the newest step the route, with its climbing, surface and legs; the steps become
one saved version. A surface that is not known (None) is looked up again once a day's route
is saved.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDayAlternative, PlanRouteVersion
from move.db.models.plan_route_versions import DRAFT, MAX_LABEL_LENGTH, SAVED, UNDONE
from move.db.queries import route_versions as versions
from move.db.queries.plan_day_edits import lock_day
from move.db.queries.plan_surfaces import DONE
from move.db.queries.route_geometry import Route, same_route
from move.planning.legs import RouteLeg, imported_legs, legs_from_json, legs_json
from move.planning.route_subject import RouteSubject
from move.planning.surfaces import SurfaceStretch

MAX_SAVED_VERSIONS = 20
BEFORE_EDITING = "Route vóór het bewerken"
LABEL_SEPARATOR = " · "
ELLIPSIS = "…"


@dataclass(frozen=True)
class WorkingRoute:
    """A route with its surface (None: not known) and its legs, as the editor shows it or a
    change makes it."""

    route: Route
    surfaces: list[SurfaceStretch] | None
    legs: list[RouteLeg] = field(default_factory=imported_legs)


@dataclass(frozen=True)
class Concept:
    """The versions of a route by kind, oldest first."""

    saved: list[PlanRouteVersion]
    drafts: list[PlanRouteVersion]
    undone: list[PlanRouteVersion]

    @property
    def is_open(self) -> bool:
        """Whether there are steps not saved: to save, undo, do again or throw away."""
        return bool(self.drafts or self.undone)


def concept_of(session: Session, subject: RouteSubject) -> Concept:
    """The route's saved versions and the steps of its concept."""
    rows = versions.day_versions(session, subject.day.id, subject.alternative_id)
    by_kind = {kind: [row for row in rows if row.kind == kind] for kind in (SAVED, DRAFT, UNDONE)}
    return Concept(by_kind[SAVED], by_kind[DRAFT], by_kind[UNDONE])


def surfaces_json(stretches: list[SurfaceStretch] | None) -> list | None:
    """Stretches as stored with a version: [start, end, surface, osm_surface] each."""
    if stretches is None:
        return None
    return [[s.start_fraction, s.end_fraction, s.surface, s.osm_surface] for s in stretches]


def surfaces_from_json(rows: list | None) -> list[SurfaceStretch] | None:
    """The stretches stored with a version."""
    return None if rows is None else [SurfaceStretch(*row) for row in rows]


def day_surface(session: Session, day: PlanDay) -> list[SurfaceStretch] | None:
    """The day's stored surface, if it is known."""
    return versions.day_stretches(session, day.id) if day.surface_status == DONE else None


def version_route(version: PlanRouteVersion) -> WorkingRoute:
    """The route, surface and legs of a version."""
    surfaces = surfaces_from_json(version.surfaces)
    return WorkingRoute(version.route, surfaces, legs_from_json(version.legs))


def day_route(session: Session, day: PlanDay) -> WorkingRoute:
    """The day's own route, surface and legs."""
    return WorkingRoute(day.route, day_surface(session, day), versions.day_legs(session, day.id))


def alternative_route(alternative: PlanDayAlternative) -> WorkingRoute:
    """An alternative's route, surface and legs."""
    surfaces = surfaces_from_json(alternative.surfaces)
    return WorkingRoute(alternative.route, surfaces, legs_from_json(alternative.legs))


def own_route(session: Session, subject: RouteSubject) -> WorkingRoute:
    """The route as saved, with its surface and legs."""
    if subject.alternative is None:
        return day_route(session, subject.day)
    return alternative_route(subject.alternative)


def working_route(session: Session, subject: RouteSubject, concept: Concept) -> WorkingRoute:
    """The route being edited: the newest step of the concept, else the route as saved."""
    if concept.drafts:
        return version_route(concept.drafts[-1])
    return own_route(session, subject)


def add_version(
    session: Session, subject: RouteSubject, kind: str, label: str, route: WorkingRoute
) -> None:
    """Store a version of the route."""
    version = PlanRouteVersion(day_id=subject.day.id, kind=kind, label=label[:MAX_LABEL_LENGTH])
    version.alternative_id = subject.alternative_id
    version.route, version.surfaces = route.route, surfaces_json(route.surfaces)
    version.legs = legs_json(route.legs)
    session.add(version)
    session.flush()


def keep_own_route(session: Session, subject: RouteSubject, concept: Concept) -> None:
    """Keep the route as a saved version, unless the newest saved one is that route."""
    if concept.saved and same_route(session, concept.saved[-1].route, subject.route):
        return
    add_version(session, subject, SAVED, BEFORE_EDITING, own_route(session, subject))


def add_step(session: Session, subject: RouteSubject, change: WorkingRoute, label: str) -> None:
    """A new step in the concept; steps that were undone can no longer be done again."""
    lock_day(session, subject.day)
    concept = concept_of(session, subject)
    versions.delete_kinds(session, subject.day.id, (UNDONE,), subject.alternative_id)
    if not concept.drafts:
        keep_own_route(session, subject, concept)
    add_version(session, subject, DRAFT, label, change)


def undo_step(session: Session, subject: RouteSubject) -> bool:
    """The newest step is undone; False if there is none."""
    lock_day(session, subject.day)
    drafts = concept_of(session, subject).drafts
    if drafts:
        drafts[-1].kind = UNDONE
    return bool(drafts)


def redo_step(session: Session, subject: RouteSubject) -> bool:
    """The step undone last is done again; False if there is none."""
    lock_day(session, subject.day)
    undone = concept_of(session, subject).undone
    if undone:
        undone[0].kind = DRAFT
    return bool(undone)


def discard_concept(session: Session, subject: RouteSubject) -> bool:
    """Throw the concept away: the route stays as it is. False if there was none."""
    lock_day(session, subject.day)
    is_open = concept_of(session, subject).is_open
    versions.delete_kinds(session, subject.day.id, (DRAFT, UNDONE), subject.alternative_id)
    return is_open
