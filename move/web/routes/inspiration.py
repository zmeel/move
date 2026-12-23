"""The page Inspiratie: the viewer's own collection of example routes, to upload GPX files, give
a route a name, a note and a link, and delete it. Showing a route in a plan is in
plan_inspiration.py.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.models import InspirationRoute
from move.db.queries.inspiration import own_inspiration, own_inspirations
from move.planning.import_inspiration import InspirationImport, import_inspirations
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.formatting import route_numbers_text
from move.web.inspiration_forms import parse_inspiration_form
from move.web.plan_uploads import uploaded_files
from move.web.templating import templates
from move.web.viewer import CurrentViewer, current_viewer

HTTP_SEE_OTHER = 303
HTTP_NOT_FOUND = 404
PAGE = "/plans/inspiration"

router = APIRouter(prefix=PAGE, dependencies=[Depends(current_viewer)])
form_router = APIRouter(prefix=PAGE, dependencies=[Depends(current_viewer), Depends(verify_csrf)])


def inspiration_of(
    session: DatabaseSession, viewer: CurrentViewer, inspiration_id: int
) -> InspirationRoute:
    """Dependency: a route of the viewer's own collection, else 404."""
    route = own_inspiration(session, inspiration_id, viewer.user_id)
    if route is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze inspiratieroute bestaat niet.")
    return route


OwnInspiration = Annotated[InspirationRoute, Depends(inspiration_of)]


def to_inspiration(anchor: str = "") -> RedirectResponse:
    """Back to the collection."""
    return RedirectResponse(PAGE + anchor, status_code=HTTP_SEE_OTHER)


def flash_import(request: Request, result: InspirationImport) -> None:
    """Say how many routes were added, and why a file was refused."""
    if result.routes:
        noun = "inspiratieroute" if result.routes == 1 else "inspiratieroutes"
        flash(request, f"{result.routes} {noun} toegevoegd.", "success")
    for error in result.errors:
        flash(request, f"Niet ingelezen: {error}", "error")


@router.get("", response_class=HTMLResponse)
def inspiration_page(
    request: Request, session: DatabaseSession, viewer: CurrentViewer
) -> HTMLResponse:
    """The collection on a map and in a list."""
    rows = own_inspirations(session, viewer.user_id)
    routes = [(row, route_numbers_text(row.distance_m, row.ascent_m)) for row in rows]
    return templates.TemplateResponse(request, "inspiration.html", {"routes": routes})


@form_router.post("")
async def upload(request: Request, session: DatabaseSession, viewer: CurrentViewer) -> Response:
    """Add the routes of the chosen GPX files to the collection."""
    files = await uploaded_files(await request.form())
    if not files:
        flash(request, "Kies eerst een of meer GPX-bestanden.", "error")
        return to_inspiration()
    result = import_inspirations(session, files, viewer.user_id)
    session.commit()
    flash_import(request, result)
    return to_inspiration()


@form_router.post("/{inspiration_id}")
def change(
    request: Request, session: DatabaseSession, route: OwnInspiration, form: FormFields
) -> Response:
    """Change the name, the note and the link; a refused form changes nothing."""
    result = parse_inspiration_form(form)
    if result.errors:
        flash(request, " ".join(result.errors.values()), "error")
        return to_inspiration(f"#inspiration-{route.id}")
    for field, value in result.values.items():
        setattr(route, field, value)
    session.commit()
    flash(request, f"{route.name} is opgeslagen.", "success")
    return to_inspiration(f"#inspiration-{route.id}")


@form_router.post("/{inspiration_id}/delete")
def delete(request: Request, session: DatabaseSession, route: OwnInspiration) -> Response:
    """Delete the route; every plan that shows it loses it too."""
    name = route.name
    session.delete(route)
    session.commit()
    flash(request, f"{name} is verwijderd.", "success")
    return to_inspiration()
