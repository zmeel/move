"""The sport summaries of the competition page: walking, cycling and spinning per person."""

from collections.abc import Callable
from dataclasses import dataclass

from move.analysis.sport_summary import (
    SportTotals,
    average_distance_m,
    average_pte,
    average_speed_ms,
    average_trimp,
)
from move.web.competition_charts import hours_text
from move.web.formatting import (
    EMPTY,
    M_PER_KM,
    S_PER_HOUR,
    dutch_decimal,
    speed_kmh_text,
    whole_text,
)

SUMMARY_SPORTS = ("walking", "cycling", "indoor_cycling")
KM_DECIMALS = 1
PTE_DECIMALS = 1

Show = Callable[[SportTotals], str]


def km_text(distance_m: float | None) -> str:
    """'123,4 km', or a dash without a distance."""
    return EMPTY if not distance_m else f"{dutch_decimal(distance_m / M_PER_KM, KM_DECIMALS)} km"


def pte_text(pte: float | None) -> str:
    """'3,2', or a dash without a PTE."""
    return EMPTY if pte is None else dutch_decimal(pte, PTE_DECIMALS)


def distance_rows(per_workout: str) -> list[tuple[str, Show]]:
    """Total distance, mean distance per workout and mean speed."""
    return [
        ("Totale afstand", lambda totals: km_text(totals.distance_m)),
        (f"Gemiddeld per {per_workout}", lambda totals: km_text(average_distance_m(totals))),
        ("Gemiddelde snelheid", lambda totals: speed_kmh_text(average_speed_ms(totals))),
    ]


SPEED_NOTE = "Snelheid = totale afstand / totale duur."
SUMMARY_NOTES = {
    "walking": SPEED_NOTE,
    "cycling": SPEED_NOTE,
    "indoor_cycling": (
        "TRIMP zonder uitschieters boven 200. PTE: Peak Training Effect van Suunto (1–5)."
    ),
}

SUMMARY_ROWS: dict[str, list[tuple[str, Show]]] = {
    "walking": distance_rows("wandeling"),
    "cycling": distance_rows("tocht"),
    "indoor_cycling": [
        ("Totale duur", lambda totals: hours_text(totals.duration_s / S_PER_HOUR)),
        ("Gemiddelde TRIMP", lambda totals: whole_text(average_trimp(totals))),
        ("Gemiddelde PTE", lambda totals: pte_text(average_pte(totals))),
    ],
}


@dataclass(frozen=True)
class SummaryRow:
    """One figure of every person, in the order of the standings."""

    label: str
    texts: list[str]


@dataclass(frozen=True)
class SportSummary:
    """The summary of one sport: its name, rows and how its averages are calculated."""

    name: str
    rows: list[SummaryRow]
    note: str


def sport_summary(
    name: str, code: str, totals: dict[str, SportTotals], people: list
) -> SportSummary:
    """The rows of one sport; a person who did not do it gets dashes."""
    rows = [
        SummaryRow(
            label, [show(totals[person]) if person in totals else EMPTY for person in people]
        )
        for label, show in SUMMARY_ROWS[code]
    ]
    return SportSummary(name, rows, SUMMARY_NOTES[code])


def sport_summaries(
    all_totals: list[SportTotals], people: list[str], sport_names: dict[str, str]
) -> list[SportSummary]:
    """Walking, cycling and spinning, each only when someone did it this season."""
    summaries = []
    for code in SUMMARY_SPORTS:
        totals = {totals.person: totals for totals in all_totals if totals.sport == code}
        if totals:
            summaries.append(sport_summary(sport_names.get(code, code), code, totals, people))
    return summaries
