"""The BRouter profiles a leg of a plan day can be routed with, with Dutch names.

Only profiles the public server brouter.de offers (misc/profiles2 of BRouter). The profile of
the settings (MOVE_BROUTER_PROFILE) is the one new legs get, and is always allowed.
"""

PROFILE_NAMES = {
    "trekking": "Fiets (toer)",
    "fastbike": "Racefiets",
    "gravel": "Gravelfiets",
    "mtb": "Mountainbike",
    "shortest": "Kortste weg",
    "hiking-mountain": "Wandelen",
}


def profile_choices(default: str) -> dict[str, str]:
    """The profiles to choose from, the default first: name per profile."""
    return {default: PROFILE_NAMES.get(default, default)} | PROFILE_NAMES


def allowed_profile(raw: str, default: str) -> str | None:
    """The profile asked for if Move offers it; the default if none was asked; else None."""
    if not raw:
        return default
    return raw if raw in profile_choices(default) else None
