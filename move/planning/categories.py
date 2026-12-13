"""Waypoint categories: their Dutch label, map symbol and the GPX symbols that mean them."""

from move.db.models.plans import WAYPOINT_CATEGORIES

DEFAULT_CATEGORY = "other"
CATEGORY_LABELS = {
    "camping": "Camping",
    "lodging": "Hotel / B&B",
    "bakery": "Bakker",
    "supermarket": "Supermarkt",
    "food": "Eten en drinken",
    "water": "Water",
    "bike_shop": "Fietsenmaker",
    "other": "Overig",
}
CATEGORY_SYMBOLS = {
    "camping": "⛺",
    "lodging": "🛏️",
    "bakery": "🥖",
    "supermarket": "🛒",
    "food": "🍽️",
    "water": "💧",
    "bike_shop": "🔧",
    "other": "📍",
}
# The <sym> a waypoint gets in a GPX file Move writes: Garmin's names where it has one, else a
# name with a word below, so the category comes back when the file is read again.
EXPORT_SYMBOLS = {
    "camping": "Campground",
    "lodging": "Lodging",
    "bakery": "Bakery",
    "supermarket": "Shopping Center",
    "food": "Restaurant",
    "water": "Drinking Water",
    "bike_shop": "Bike Shop",
    "other": "Flag, Blue",
}
# Words in a GPX <sym> (Garmin and others) that point to a category; checked in this order.
SYMBOL_WORDS = (
    ("camp", "camping"),
    ("lodging", "lodging"),
    ("hotel", "lodging"),
    ("bakery", "bakery"),
    ("shopping", "supermarket"),
    ("grocery", "supermarket"),
    ("restaurant", "food"),
    ("food", "food"),
    ("water", "water"),
    ("bike", "bike_shop"),
)


def category_choices() -> list[tuple[str, str]]:
    """(code, Dutch label) of every category, in the order of the model."""
    return [(code, CATEGORY_LABELS[code]) for code in WAYPOINT_CATEGORIES]


def category_from_symbol(symbol: str) -> str:
    """The category a GPX symbol suggests, such as 'Campground' -> camping; else 'other'."""
    lowered = symbol.lower()
    return next((code for word, code in SYMBOL_WORDS if word in lowered), DEFAULT_CATEGORY)
