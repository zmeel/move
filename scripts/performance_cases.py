"""The queries behind the screens, as named actions for scripts/performance_test.py."""

from collections.abc import Callable
from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.workout_intensity import AnalysisSettings
from move.db.models import Workout
from move.db.queries.analysis_data import analysis_workouts
from move.db.queries.workout_detail import chart_samples
from move.db.queries.workout_list import WorkoutFilter, list_workouts
from move.geo.bounds import BoundingBox
from move.geo.heatmap import heatmap_segments
from move.geo.overlap import map_summary
from move.geo.route_lines import route_lines
from move.metrics.compute import compute_workout
from move.web.analyses.request import parse_analysis_request
from move.web.analyses.tabs import build_tab, load_inputs
from move.web.dashboard import build_dashboard

# Around the synthetic origin (45 N, 5 E): all loops, and a zoomed-in area of about 1.5 km.
WHOLE_AREA = BoundingBox(4.95, 44.97, 5.07, 45.05)
ZOOMED_AREA = BoundingBox(5.0, 44.995, 5.02, 45.008)
ALL_HISTORY = {"from": "2020-01-01", "to": "2024-12-31"}
LAST_DAY = date(2023, 9, 27)  # the last synthetic workout


def analysis_cases(session: Session, zone: ZoneInfo) -> list[tuple[str, Callable]]:
    """The analyses screen and the dashboard."""
    load_tab = parse_analysis_request({**ALL_HISTORY, "tab": "load"}, zone, LAST_DAY)
    volume_tab = parse_analysis_request({**ALL_HISTORY, "tab": "volume"}, zone, LAST_DAY)
    today = parse_analysis_request({"from": LAST_DAY.isoformat()}, zone, LAST_DAY)
    return [
        ("Analyses: tabblad Volume, alle jaren", lambda: build_tab(session, volume_tab, zone)),
        ("Analyses: tabblad Belasting, alle jaren", lambda: build_tab(session, load_tab, zone)),
        ("Dashboard", lambda: build_dashboard(load_inputs(session, today, zone))),
    ]


def map_cases(session: Session, workout_filter: WorkoutFilter) -> list[tuple[str, Callable]]:
    """The map page: summary with overlap check, heatmap and route lines."""
    return [
        ("Kaart: samenvatting met overlapcontrole", lambda: map_summary(session, workout_filter)),
        (
            "Kaart: heatmap van het hele gebied (zoom 13)",
            lambda: heatmap_segments(session, workout_filter, WHOLE_AREA, 13),
        ),
        (
            "Kaart: heatmap ingezoomd (zoom 16)",
            lambda: heatmap_segments(session, workout_filter, ZOOMED_AREA, 16),
        ),
        (
            "Kaart: losse routes, hele gebied (zoom 13)",
            lambda: route_lines(session, workout_filter, WHOLE_AREA, 13),
        ),
    ]


def workout_cases(
    session: Session, walk_id: int, workout_filter: WorkoutFilter, zone: ZoneInfo
) -> list[tuple[str, Callable]]:
    """The workout page, the worker and the workouts list."""
    walk = session.get(Workout, walk_id)
    return [
        (
            "Workoutpagina: 5000 meetpunten voor de grafieken",
            lambda: chart_samples(session, walk_id),
        ),
        (
            "Worker: metrics van één wandeling berekenen en opslaan",
            lambda: compute_workout(session, walk, AnalysisSettings(), zone),
        ),
        ("Workoutlijst: eerste pagina", lambda: list_workouts(session, workout_filter)),
        (
            "Analyses: alle workouts met metrics laden",
            lambda: analysis_workouts(session, workout_filter, zone),
        ),
    ]


def timed_cases(
    session: Session, walk_id: int, workout_filter: WorkoutFilter, zone: ZoneInfo
) -> list[tuple[str, Callable]]:
    """Every case as (Dutch label, action without arguments)."""
    return [
        *workout_cases(session, walk_id, workout_filter, zone),
        *analysis_cases(session, zone),
        *map_cases(session, workout_filter),
    ]
