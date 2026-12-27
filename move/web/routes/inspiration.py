"""The page Inspiratie: the viewer's own collection of example routes, to upload GPX files, give
a route a name, a note and a link, turn a route around, join the routes of one file, and delete
a route. Showing a route in a plan is in plan_inspiration.py.
"""

from pathlib import PurePath

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from move.db.queries.inspiration import own_inspirations
from move.db.queries.inspiration_join import join_upload, joinable_uploads
from move.planning.import_inspiration import InspirationImport, import_inspirations
from move.planning.turn_inspiration import turn_inspiration
from move.web.api.inspiration import inspiration_numbers, turned_answer
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields, wants_json
from move.web.inspiration_access import OwnInspiration
from move.web.inspiration_forms import parse_inspiration_form, parse_joining
from move.web.plan_uploads import uploaded_files
from move.web.templating import templates
from move.web.viewer import CurrentViewer, current_viewer

HTTP_SEE_OTHER = 303
PAGE = "/plans/inspiration"
MAX_INSPIRATION_FILES = 200  # a long route can have a file per stage

router = APIRouter(prefix=PAGE, dependencies=[Depends(current_viewer)])
form_router = APIRouter(prefix=PAGE, dependencies=[Depends(current_viewer), Depends(verify_csrf)])


def to_inspiration(anchor: str = "") -> RedirectResponse:
    """Back to the collection."""
    return RedirectResponse(PAGE + anchor, status_code=HTTP_SEE_OTHER)


def flash_import(request: Request, result: InspirationImport) -> None:
    """Say how many routes were added, and why a file was refused."""
    if result.routes:
        noun = "inspiratieroute" if result.routes == 1 else "inspiratieroutes"
        joined = f", uit {result.tracks} losse tochten" if result.tracks > result.routes else ""
        flash(request, f"{result.routes} {noun} toegevoegd{joined}.", "success")
    for error in result.errors:
        flash(request, f"Niet ingelezen: {error}", "error")


@router.get("", response_class=HTMLResponse)
def inspiration_page(
    request: Request, session: DatabaseSession, viewer: CurrentViewer
) -> HTMLResponse:
    """The collection on a map and in a list."""
    rows = own_inspirations(session, viewer.user_id)
    routes = [(row, inspiration_numbers(row)) for row in rows]
    context = {"routes": routes, "joinable": joinable_uploads(session, viewer.user_id)}
    return templates.TemplateResponse(request, "inspiration.html", context)


@form_router.post("")
async def upload(request: Request, session: DatabaseSession, viewer: CurrentViewer) -> Response:
    """Add the routes of the chosen GPX files to the collection, joined as chosen."""
    form = await request.form()
    files = await uploaded_files(form, MAX_INSPIRATION_FILES)
    if not files:
        flash(request, "Kies eerst een of meer GPX-bestanden.", "error")
        return to_inspiration()
    result = import_inspirations(session, files, viewer.user_id, parse_joining(form))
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


@form_router.post("/{inspiration_id}/turn")
def turn(request: Request, session: DatabaseSession, route: OwnInspiration) -> Response:
    """Turn the route around, also in every plan that shows it. A script of the page
    (inspiration_turn.js) gets what it draws anew; otherwise the page loads again."""
    turn_inspiration(session, route)
    session.commit()
    if wants_json(request):
        return JSONResponse(turned_answer(session, route.owner_user_id, route.id))
    flash(request, f"{route.name} loopt nu andersom.", "success")
    return to_inspiration(f"#inspiration-{route.id}")


@form_router.post("/{inspiration_id}/join")
def join(request: Request, session: DatabaseSession, route: OwnInspiration) -> Response:
    """Join all routes that came from the same file in the same upload, named after the file."""
    file_name = route.source_file
    kept_id, count = join_upload(session, route, PurePath(file_name).stem)
    session.commit()
    if count > 1:
        flash(request, f"{count} routes uit {file_name} zijn nu één route.", "success")
    return to_inspiration(f"#inspiration-{kept_id}")


@form_router.post("/{inspiration_id}/delete")
def delete(request: Request, session: DatabaseSession, route: OwnInspiration) -> Response:
    """Delete the route; every plan that shows it loses it too."""
    name = route.name
    session.delete(route)
    session.commit()
    flash(request, f"{name} is verwijderd.", "success")
    return to_inspiration()
