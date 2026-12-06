"""Checking the forms of the settings screen."""

from move.analysis.workout_intensity import ZONES_ON_KARVONEN
from move.web.settings_forms import (
    activity_mapping,
    parse_account_zone_form,
    parse_cycling_form,
    parse_sync_form,
    parse_zone_form,
    strength_codes,
)

KARVONEN_FORM = {"method": "karvonen", **{f"limit_{i}": str(50 + 10 * i) for i in range(6)}}


def test_zone_form_gives_a_zone_model() -> None:
    zones = parse_zone_form(KARVONEN_FORM).values["zones"]
    assert zones.method == ZONES_ON_KARVONEN and zones.limits_pct == (50, 60, 70, 80, 90, 100)


def test_zone_limits_must_rise_and_method_must_be_known() -> None:
    falling = parse_zone_form({**KARVONEN_FORM, "limit_2": "55"})
    assert "limits" in falling.errors and "zones" not in falling.values
    assert "method" in parse_zone_form({**KARVONEN_FORM, "method": "lactate"}).errors
    assert "limit_5" in parse_zone_form({**KARVONEN_FORM, "limit_5": "120"}).errors


def test_cycling_form_accepts_a_decimal_comma() -> None:
    form = {
        "bike_kg": "12,5",
        "rolling_resistance": "0.005",
        "drag_area_m2": "0.4",
        "drivetrain_efficiency": "0.96",
    }
    assert parse_cycling_form(form).values["cycling"].bike_kg == 12.5
    assert "drag_area_m2" in parse_cycling_form({**form, "drag_area_m2": "5"}).errors


def test_sync_interval_is_at_least_a_quarter_of_an_hour() -> None:
    assert parse_sync_form({"interval_minutes": "60"}).values == {"interval_minutes": 60}
    assert "interval_minutes" in parse_sync_form({"interval_minutes": "5"}).errors


def test_checkboxes_and_selects_become_codes_and_mapping() -> None:
    form = {"csrf_token": "x", "strength_pilates": "on", "activity_51": "other", "activity_x": "y"}
    assert strength_codes(form) == {"pilates"}
    assert activity_mapping(form) == {51: "other"}


def test_an_account_can_use_the_default_zones_or_its_own() -> None:
    assert parse_account_zone_form({"method": "default"}).values["zones"] is None
    own = {"method": "karvonen", **{f"limit_{i}": str(50 + 10 * i) for i in range(6)}}
    assert parse_account_zone_form(own).values["zones"].method == "karvonen"
    wrong = parse_account_zone_form({**own, "limit_0": "abc"})
    assert wrong.errors and wrong.values["method"] == "karvonen"
