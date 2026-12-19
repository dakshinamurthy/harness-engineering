"""A tile's metric by complete month: the points of its line, or the reason there is none.

Design: .sdlc/chart-output/technical-design.md D-2, D-3, D-5, D-7, D-8, D-14, SA-3, SA-4, SA-5; plan
decisions P-4, P-7; spec R-001, R-005, R-006, R-009, N-1. This module writes no query and opens nothing:
the caller hands it `run`, a function from one metric request to its result (D-14), so nothing here
imports harness/dashboard.py. Whatever goes wrong becomes a `failed` trend; nothing is raised (SA-4).
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from harness.dashboard_periods import last_complete_start
from harness.dashboard_tiles import MESSAGE_LIMIT, Tile, report_failure
# Plan decision P-7: the first day of data, from the module harness/dashboard.py already takes it from.
from harness.lake import START
from harness.sql_runner import QueryRejected, QueryResult

DRAWN = "drawn"
# R-005: fewer than two complete months, or fewer than two months with a value.
TOO_SHORT = "too_short"
# R-006: the request was refused, the query failed or the answer was not clean points.
FAILED = "failed"
# R-001: the line covers at most the last 12 complete months.
MAX_MONTHS = 12
# D-5: a line needs two months with a value.
MIN_POINTS = 2
# Review CR-2: a value of this size or more is refused. Far below it nothing breaks; far above it the chart's
# scale overflows to `nan` places (floats near 1e308) and the value's format raises (a Decimal from 1e26),
# and the page has no catch of its own. No metric of a business this page serves comes near it.
TOO_LARGE = 10 ** 15


@dataclass(frozen=True)
class TrendPoint:
    # The month's first day.
    month: date
    # None for a gap: a month with no row, or a null value (D-5). A missing value is not zero.
    value: object


@dataclass(frozen=True)
class Trend:
    """What a tile's line area shows: the points by month, or why there is no line."""
    status: str
    # One per month of the range, in order; empty unless the trend is drawn.
    points: tuple[TrendPoint, ...] = ()
    # The month the as-of date is in, when that month has not ended; it is never drawn (R-001).
    open_month: date | None = None
    # The metric layer's warning for a drawn trend (D-3); the reason for a failed one (D-12).
    message: str = ""
    # The query behind the points, for the Trend pop-up (D-6); kept only for a drawn trend.
    query: QueryResult | None = None
    # The metric request that was sent for those points, for the pop-up to print as it ran (review CR-3);
    # kept only for a drawn trend, as the query is.
    request: dict | None = None


def tile_trend(run, tile: Tile, as_of: date) -> Trend:
    """The tile's metric by complete month as of this date. `run` answers one metric request."""
    # SA-4: the whole body is inside the catch, so a trend can never stop a tile or the page (N-1).
    try:
        months, still_open = trend_months(as_of), open_month(as_of)
        if len(months) < MIN_POINTS:
            return Trend(TOO_SHORT, open_month=still_open)
        request = _request(tile, months)
        result = run(request)
        points = _clean_points(result, months)
        if sum(point.value is not None for point in points) < MIN_POINTS:
            # It has no pop-up, so no query is kept (design, "Data model", step 3).
            return Trend(TOO_SHORT, open_month=still_open)
        # D-3: the first warning is the one about data that has not fully arrived.
        message = result.warnings[0] if result.warnings else ""
        return Trend(DRAWN, points, still_open, message, result, request)
    except QueryRejected as error:
        if error.__cause__ is not None:
            return Trend(FAILED, message=report_failure("trend of tile", tile, error))
        # D-12: a refusal carries no cause; its text is the metric layer's own sentence, and nothing is printed.
        return Trend(FAILED, message=str(error)[:MESSAGE_LIMIT])
    except Exception as error:  # SA-4, I-7: any error while building a trend is that trend's own state.
        return Trend(FAILED, message=report_failure("trend of tile", tile, error))


def trend_months(as_of: date) -> tuple[date, ...]:
    """The first days of the complete months a trend covers as of this date, oldest first (D-7)."""
    last = _month_number(last_complete_start(as_of, "month"))
    # Never before the first day of data: the metric layer refuses an earlier `from`.
    first = max(last - MAX_MONTHS + 1, _month_number(START))
    return tuple(_month(number) for number in range(first, last + 1))


def open_month(as_of: date) -> date | None:
    """The first day of the as-of date's month when that month has not ended, else None."""
    this_month = as_of.replace(day=1)
    return None if last_complete_start(as_of, "month") == this_month else this_month


def _request(tile: Tile, months: tuple[date, ...]) -> dict:
    """The one metric request for a trend. SA-3: these five keys at most, and never `compare`."""
    last_day = _month(_month_number(months[-1]) + 1) - timedelta(days=1)
    request = {"metric": tile.metric, "from": months[0].isoformat(), "to": last_day.isoformat(), "every": "month"}
    if tile.where:
        request["where"] = tile.where
    return request


def _clean_points(result: QueryResult, months: tuple[date, ...]) -> tuple[TrendPoint, ...]:
    """The answer laid over the months of the range; ValueError unless every row is a clean point (SA-4, I-12)."""
    if result.truncated:
        raise ValueError("the trend's rows were cut by the row cap")
    period_at, value_at = result.columns.index("period"), result.columns.index("value")
    values = {}
    for row in result.rows:
        month, value = row[period_at], row[value_at]
        # `type(...) is date`: a date with a time is a subclass of a date and is not a month of the range.
        if type(month) is not date or month not in months or month in values:
            raise ValueError(f"{month!r} is not one month of the range, once")
        if not _is_clean(value):
            raise ValueError(f"the value for {month} is not a finite number the page can draw")
        values[month] = value
    return tuple(TrendPoint(month, values.get(month)) for month in months)


def _is_clean(value) -> bool:
    """True for None or a finite number the page can draw: all the chart module may ever be given (I-12)."""
    if value is None:
        return True
    # A bool is an int to isinstance, and is not a value of any metric.
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return False
    return math.isfinite(value) and abs(value) < TOO_LARGE


def _month_number(day: date) -> int:
    """Months counted from year 0, so a range is plain subtraction across a year's end."""
    return day.year * 12 + day.month - 1


def _month(number: int) -> date:
    return date(number // 12, number % 12 + 1, 1)
