"""Build the page of one workout: key figures, cleaning, laps, zones, map and charts."""

from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.models import Workout, WorkoutSuuntoThresholds
from move.db.queries.dfa import dfa_of
from move.db.queries.suunto_thresholds import thresholds_of
from move.db.queries.workout_detail import WorkoutDetail, laps_of, metrics_of
from move.metrics.settings import zone_model_for_account
from move.web.formatting import (
    distance_km_text,
    duration_text,
    pace_text,
    speed_kmh_text,
    whole_text,
)
from move.web.templating import templates
from move.web.workout_dfa_view import dfa_view
from move.web.workout_metrics_view import metrics_view
from move.web.workout_zones import zone_summary

S_PER_HOUR = 3600
PACE_SPORTS = ("walking",)  # walkers think in minutes per kilometre


def movement_figures(workout: Workout, sport_code: str) -> list[tuple[str, str]]:
    """Distance, speed and climbing; empty for workouts without distance."""
    if not workout.distance_m:
        return []
    figures = [
        ("Afstand", distance_km_text(workout.distance_m)),
        ("Gem. snelheid", speed_kmh_text(workout.avg_speed_ms)),
        ("Max. snelheid", speed_kmh_text(workout.max_speed_ms)),
        (
            "Stijgen / dalen",
            f"{whole_text(workout.ascent_m, 'm')} / {whole_text(workout.descent_m, 'm')}",
        ),
    ]
    if sport_code in PACE_SPORTS:
        figures.insert(2, ("Gem. tempo", pace_text(workout.avg_speed_ms)))
    return figures


def figure(label: str, value: float | None, text: str) -> tuple[str, str] | None:
    """Return (label, text) when the value is known and not zero, else None."""
    return (label, text) if value else None


def pte_text(pte: float | None) -> str:
    """Peak Training Effect with one decimal and a Dutch comma, e.g. '3,4'."""
    return f"{pte or 0:.1f}".replace(".", ",")


def body_figures(workout: Workout) -> list[tuple[str, str]]:
    """Heart rate, cadence, energy and Suunto's own derived values, where known."""
    recovery_h = (workout.suunto_recovery_time_s or 0) / S_PER_HOUR
    vo2max_text = f"{workout.vo2max or 0:.1f}".replace(".", ",")
    figures = [
        figure("Gem. / max. hartslag", workout.avg_hr, f"{workout.avg_hr} / {workout.max_hr} bpm"),
        figure("Gem. cadans", workout.avg_cadence, whole_text(workout.avg_cadence, "/min")),
        figure("Energie", workout.energy_kcal, whole_text(workout.energy_kcal, "kcal")),
        figure("Stappen", workout.steps, whole_text(workout.steps)),
        figure("Suunto TSS", workout.suunto_tss, whole_text(workout.suunto_tss)),
        figure("Suunto PTE", workout.suunto_pte, pte_text(workout.suunto_pte)),
        figure("Suunto-hersteltijd", recovery_h, whole_text(recovery_h, "uur")),
        figure("VO2max (Suunto)", workout.vo2max, vo2max_text),
    ]
    return [item for item in figures if item is not None]


def threshold_figures(thresholds: WorkoutSuuntoThresholds | None) -> list[tuple[str, str]]:
    """Suunto ZoneSense's aerobic and anaerobic threshold, where the watch wrote them."""
    if thresholds is None:
        return []
    aerobic_bpm, anaerobic_bpm = (
        thresholds.aerobic_threshold_bpm,
        thresholds.anaerobic_threshold_bpm,
    )
    figures = [
        figure("Aerobe drempel (Suunto)", aerobic_bpm, whole_text(aerobic_bpm, "bpm")),
        figure("Anaerobe drempel (Suunto)", anaerobic_bpm, whole_text(anaerobic_bpm, "bpm")),
    ]
    return [item for item in figures if item is not None]


def cleaning_notes(workout: Workout) -> list[str]:
    """Describe in Dutch what the import cleaned in this workout (SPEC section 8.8)."""
    report = workout.cleaning_report or {}
    texts = {
        "gps_points_removed": "GPS-uitschieter(s) verwijderd",
        "hr_values_removed": "onmogelijke hartslagwaarde(n) verwijderd",
        "hr_values_interpolated": "korte hartslaggat(en) opgevuld",
    }
    return [f"{report[key]} {text}" for key, text in texts.items() if report.get(key)]


def source_text(workout: Workout) -> str:
    """Explain where the data of the workout comes from."""
    if workout.source == "fit":
        return f"FIT-bestand van {workout.device_name or 'onbekend horloge'}"
    if workout.is_manually_added:
        return "Handmatig toegevoegd: alleen de samenvatting"
    return "Alleen de samenvatting van Sports Tracker (geen meetpunten)"


def page_figures(session: Session, detail: WorkoutDetail) -> list[tuple[str, str]]:
    """The key figures at the top: movement, body, Suunto's values and thresholds."""
    workout = detail.workout
    thresholds = threshold_figures(thresholds_of(session, workout.id))
    return movement_figures(workout, detail.sport_code) + body_figures(workout) + thresholds


def render_workout_page(request: Request, session: Session, detail: WorkoutDetail) -> HTMLResponse:
    """Render the workout page; the map and charts load their data from the JSON API."""
    workout = detail.workout
    zone = ZoneInfo(get_settings().display_timezone)
    metrics = metrics_of(session, workout.id)
    zone_model = zone_model_for_account(session, workout.account_id)
    context = {
        "detail": detail,
        "workout": workout,
        "duration": duration_text(workout.duration_s),
        "figures": page_figures(session, detail),
        "cleaning_notes": cleaning_notes(workout),
        "source_text": source_text(workout),
        "laps": laps_of(session, workout.id),
        "zones": zone_summary(session, workout, zone, zone_model, metrics),
        "metrics": metrics_view(metrics),
        "dfa": dfa_view(dfa_of(session, workout.id)),
        "has_route": workout.route is not None,
    }
    return templates.TemplateResponse(request, "workout_detail.html", context)
