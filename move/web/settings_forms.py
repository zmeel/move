"""Read and check the forms of the settings screen. Pure: form fields in, values and errors out."""

from collections.abc import Mapping

from move.analysis.speed_model import CyclingModel
from move.analysis.workout_intensity import ZoneModel
from move.metrics.settings import ZONE_LIMIT_COUNT, ZONE_METHODS
from move.web.forms import FormResult, NumberRule, add_number

ZONE_LIMIT_RULE = NumberRule(float, 1, 100, "Zonegrens", required=True)
CYCLING_RULES = {
    "bike_kg": NumberRule(float, 3, 40, "Gewicht fiets", required=True),
    "rolling_resistance": NumberRule(float, 0.001, 0.03, "Rolweerstand", required=True),
    "drag_area_m2": NumberRule(float, 0.1, 1.2, "Luchtweerstand (CdA)", required=True),
    "drivetrain_efficiency": NumberRule(float, 0.8, 1.0, "Rendement aandrijving", required=True),
}
SYNC_INTERVAL_RULE = NumberRule(int, 15, 10_080, "Interval", required=True)
STRENGTH_PREFIX = "strength_"
ACTIVITY_PREFIX = "activity_"


def zone_limit_names() -> list[str]:
    """Form field names of the six zone limits."""
    return [f"limit_{index}" for index in range(ZONE_LIMIT_COUNT)]


def parse_zone_form(form: Mapping[str, str]) -> FormResult:
    """Method (HRmax or Karvonen) and six rising limits in percent; result value 'zones'."""
    result = FormResult()
    for name in zone_limit_names():
        add_number(result, form, name, ZONE_LIMIT_RULE)
    if form.get("method") not in ZONE_METHODS:
        result.errors["method"] = "Kies een zonemodel."
    if result.errors:
        return result
    limits = tuple(result.values[name] for name in zone_limit_names())
    if any(lower >= upper for lower, upper in zip(limits, limits[1:], strict=False)):
        result.errors["limits"] = "De zonegrenzen moeten van laag naar hoog oplopen."
    else:
        result.values["zones"] = ZoneModel(form["method"], limits)
    return result


DEFAULT_ZONES = "default"  # an account's choice to use the zones of the settings screen


def parse_account_zone_form(form: Mapping[str, str]) -> FormResult:
    """An account's zones: the default (value 'zones' None) or its own model."""
    if form.get("method") == DEFAULT_ZONES:
        return FormResult(values={"zones": None, "method": DEFAULT_ZONES})
    result = parse_zone_form(form)
    result.values["method"] = form.get("method", "")
    return result


def parse_cycling_form(form: Mapping[str, str]) -> FormResult:
    """The four values of the cycling power model; result value 'cycling'."""
    result = FormResult()
    for name, rule in CYCLING_RULES.items():
        add_number(result, form, name, rule)
    if not result.errors:
        result.values["cycling"] = CyclingModel(**result.values)
    return result


def parse_sync_form(form: Mapping[str, str]) -> FormResult:
    """The synchronisation interval in minutes (at least 15, at most a week)."""
    result = FormResult()
    add_number(result, form, "interval_minutes", SYNC_INTERVAL_RULE)
    return result


def strength_codes(form: Mapping[str, str]) -> set[str]:
    """Sport codes whose 'counts as strength' box is ticked."""
    return {name.removeprefix(STRENGTH_PREFIX) for name in form if name.startswith(STRENGTH_PREFIX)}


def activity_mapping(form: Mapping[str, str]) -> dict[int, str]:
    """activityId to chosen sport code, from fields named activity_<id>."""
    mapping = {}
    for name, sport_code in form.items():
        suffix = name.removeprefix(ACTIVITY_PREFIX)
        if name.startswith(ACTIVITY_PREFIX) and suffix.isdecimal():
            mapping[int(suffix)] = sport_code
    return mapping
