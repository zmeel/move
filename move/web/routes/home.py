"""Start page. Until the dashboard exists (phase 5) it shows what Move can do so far."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.db.queries.accounts import account_overviews
from move.web.auth import require_admin
from move.web.dependencies import DatabaseSession
from move.web.templating import templates

router = APIRouter(dependencies=[Depends(require_admin)])

# Screens from SPEC section 10, in menu order, with the phase in which they arrive.
PLANNED_SCREENS = [
    ("Dashboard", 5),
    ("Workouts", 3),
    ("Kaart", 4),
    ("Analyses", 5),
    ("Instellingen", 5),
]


@router.get("/", response_class=HTMLResponse)
def home(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Show the start page with the accounts and the screens still to come."""
    context = {"overviews": account_overviews(session), "planned_screens": PLANNED_SCREENS}
    return templates.TemplateResponse(request, "home.html", context)
