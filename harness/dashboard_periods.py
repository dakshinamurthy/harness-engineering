"""Turns a tile's period into dates relative to the as-of date. Pure date arithmetic.

Design: .sdlc/dashboard-tile/technical-design.md, "Periods", D-3, D-9, RA-2; spec R-004. A month or quarter is
complete when its last day is on or before the as-of date. Nothing here knows where the data starts:
a period that lies before it is still worked out, and harness/dashboard.py decides what the tile says.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from harness.dashboard_tiles import Tile

# Written out so a label never depends on the machine's locale.
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")
MONTHS_IN = {"month": 1, "quarter": 3}
LAST_COMPLETE_MONTH = "last complete month"
LAST_COMPLETE_QUARTER = "last complete quarter"
FIXED_DATES = "fixed dates"


@dataclass(frozen=True)
class Period:
    """The days a tile covers, and the days before them it is compared with."""
    start: date
    end: date
    kind: str
    label: str
    # "month" or "quarter" when the period is one whole calendar period: the metric layer then compares it itself.
    every: str = ""
    # None and "" when there is nothing to compare with.
    previous_start: date | None = None
    previous_end: date | None = None
    previous_label: str = ""


def resolve_period(tile: Tile, as_of: date) -> Period:
    """The tile's period as of this date; ValueError for a period name or a date this module cannot read."""
    if tile.start or tile.end:
        return _fixed(date.fromisoformat(tile.start), date.fromisoformat(tile.end))
    if tile.period == "last_complete_month":
        return last_complete_month(as_of)
    if tile.period == "last_complete_quarter":
        return _whole(last_complete_start(as_of, "quarter"), "quarter", LAST_COMPLETE_QUARTER)
    if tile.period == "month_to_date":
        return _to_date(as_of, "month")
    if tile.period == "quarter_to_date":
        return _to_date(as_of, "quarter")
    raise ValueError(f"unknown period {tile.period!r} on tile {tile.key!r}")


def last_complete_month(as_of: date) -> Period:
    """The last complete month and the month before it: the tiles' rule, public for the monitor (monitor P-3)."""
    return _whole(last_complete_start(as_of, "month"), "month", LAST_COMPLETE_MONTH)


def last_complete_start(as_of: date, every: str) -> date:
    """The first day of the last month or quarter that has ended as of this date (public for chart-output D-7)."""
    start = _first_day(as_of, every)
    if _last_day(start, every) == as_of:
        return start
    return _first_day(start - timedelta(days=1), every)


def _whole(start: date, every: str, kind: str) -> Period:
    """One whole calendar month or quarter, against the one before it."""
    previous_end = start - timedelta(days=1)
    previous_start = _first_day(previous_end, every)
    return Period(start=start, end=_last_day(start, every), kind=kind, label=_whole_label(start, every),
                  every=every, previous_start=previous_start, previous_end=previous_end,
                  previous_label=_whole_label(previous_start, every))


def _to_date(as_of: date, every: str) -> Period:
    """From the start of the month or quarter to the as-of date, against the same days one period back (D-3)."""
    start = _first_day(as_of, every)
    previous_start = _months_back(start, MONTHS_IN[every])
    if as_of == _last_day(start, every):
        # RA-2: a period that ends its month or quarter is whole, so it is compared with the whole one
        # before: 1 to 30 April against 1 to 31 March, not against March held to its 30th.
        previous_end = start - timedelta(days=1)
    else:
        previous_end = _months_back(as_of, MONTHS_IN[every])
    return Period(start=start, end=as_of, kind=f"{every} to date", label=_days_label(start, as_of),
                  previous_start=previous_start, previous_end=previous_end,
                  previous_label=_days_label(previous_start, previous_end))


def _fixed(start: date, end: date) -> Period:
    # D-9: only a range that is exactly one calendar month or quarter has a like period before it.
    for every in ("month", "quarter"):
        if start == _first_day(start, every) and end == _last_day(start, every):
            return _whole(start, every, FIXED_DATES)
    return Period(start=start, end=end, kind=FIXED_DATES, label=_days_label(start, end))


def _first_day(day: date, every: str) -> date:
    if every == "quarter":
        return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
    return day.replace(day=1)


def _last_day(start: date, every: str) -> date:
    """The last day of the month or quarter that begins on `start`."""
    months = start.month - 1 + MONTHS_IN[every]
    return date(start.year + months // 12, months % 12 + 1, 1) - timedelta(days=1)


def _months_back(day: date, months: int) -> date:
    """The same day of the month that many months earlier, held to that month's last day (30 March -> 28 February)."""
    count = day.year * 12 + day.month - 1 - months
    first = date(count // 12, count % 12 + 1, 1)
    return first.replace(day=min(day.day, _last_day(first, "month").day))


def short_month_label(month: date) -> str:
    """ "Jan 2026": the month as a chart names it (chart-output design, "Changes by layer")."""
    # The first three letters of the written-out names, so this label never depends on the locale either.
    return f"{MONTH_NAMES[month.month - 1][:3]} {month.year}"


def _whole_label(start: date, every: str) -> str:
    if every == "month":
        return f"{MONTH_NAMES[start.month - 1]} {start.year}"
    return f"{MONTH_NAMES[start.month - 1]} to {MONTH_NAMES[start.month + 1]} {start.year}"


def _days_label(start: date, end: date) -> str:
    """The days as words, saying each month and year once: "1 to 14 May 2026", "1 April to 14 May 2026"."""
    last = f"{end.day} {MONTH_NAMES[end.month - 1]} {end.year}"
    if start == end:
        return last
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} to {last}"
    if start.year == end.year:
        return f"{start.day} {MONTH_NAMES[start.month - 1]} to {last}"
    return f"{start.day} {MONTH_NAMES[start.month - 1]} {start.year} to {last}"
