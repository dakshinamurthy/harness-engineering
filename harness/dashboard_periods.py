"""Turns a tile's period into dates relative to the as-of date. Pure date arithmetic.

Design: .sdlc/dashboard-tile/technical-design.md, "Periods"; spec R-004. A month is complete when its
last day is on or before the as-of date. The other period kinds are task T-002.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from harness.dashboard_tiles import Tile

# Written out so a label never depends on the machine's locale.
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


@dataclass(frozen=True)
class Period:
    """The days a tile covers, and the days before them it is compared with."""
    start: date
    end: date
    kind: str
    label: str
    # "month" when the period is one whole calendar month: the metric layer then compares it itself.
    every: str = ""
    # None and "" when there is nothing to compare with.
    previous_start: date | None = None
    previous_end: date | None = None
    previous_label: str = ""


def resolve_period(tile: Tile, as_of: date) -> Period:
    """The tile's period as of this date; ValueError for a period name this module does not know."""
    if tile.period == "last_complete_month":
        return _last_complete_month(as_of)
    raise ValueError(f"unknown period {tile.period!r} on tile {tile.key!r}")


def _last_complete_month(as_of: date) -> Period:
    # The day after the as-of date starts a new month only when the as-of date ends one (R-004).
    month_is_complete = (as_of + timedelta(days=1)).day == 1
    end = as_of if month_is_complete else as_of.replace(day=1) - timedelta(days=1)
    start = end.replace(day=1)
    previous_end = start - timedelta(days=1)
    return Period(start=start, end=end, kind="last complete month", label=_month_label(start), every="month",
                  previous_start=previous_end.replace(day=1), previous_end=previous_end,
                  previous_label=_month_label(previous_end))


def _month_label(day: date) -> str:
    return f"{MONTH_NAMES[day.month - 1]} {day.year}"
