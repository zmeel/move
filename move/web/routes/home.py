"""Start page. In phase 1 it only shows that Move runs; the dashboard follows later."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from move import __version__
from move.web.templating import templates

router = APIRouter()

# Screens from SPEC section 10, in menu order, with the phase in which they arrive.
PLANNED_SCREENS = [
    ("Dashboard", 5),
    ("Workouts", 3),
    ("Kaart", 4),
    ("Analyses", 5),
    ("Accounts", 2),
    ("Instellingen", 2),
]


@router.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """Show the start page."""
    context = {"version": __version__, "planned_screens": PLANNED_SCREENS}
    return templates.TemplateResponse(request, "home.html", context)
