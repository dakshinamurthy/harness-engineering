"""Every period kind as dates, and the change between two values (dashboard-tile T-002).

TC-020 to TC-022, TC-024 and the period half of TC-035. Every expected date and label is written out
by hand here from the design's "Periods" table; none is taken from dashboard code.
"""

from datetime import date
from decimal import Decimal

import pytest

from harness.dashboard import change_between
from harness.dashboard_periods import resolve_period
from harness.dashboard_tiles import Tile
from tests.dashboard_support import APRIL_30, JANUARY_20, MAY_14


def tile(period: str = "last_complete_month", start: str = "", end: str = "") -> Tile:
    return Tile(key="k", title="T", metric="net_revenue", period=period, start=start, end=end)


def days(period) -> tuple:
    return (period.start, period.end, period.previous_start, period.previous_end)


# TC-020
def test_the_last_complete_quarter_as_of_14_may():
    period = resolve_period(tile("last_complete_quarter"), MAY_14)
    assert days(period) == (date(2026, 1, 1), date(2026, 3, 31), date(2025, 10, 1), date(2025, 12, 31))
    assert (period.kind, period.every) == ("last complete quarter", "quarter")
    assert (period.label, period.previous_label) == ("January to March 2026", "October to December 2025")


# TC-020
def test_month_to_date_as_of_14_may():
    period = resolve_period(tile("month_to_date"), MAY_14)
    assert days(period) == (date(2026, 5, 1), date(2026, 5, 14), date(2026, 4, 1), date(2026, 4, 14))
    assert (period.kind, period.every) == ("month to date", "")
    assert (period.label, period.previous_label) == ("1 to 14 May 2026", "1 to 14 April 2026")


# TC-020
def test_quarter_to_date_as_of_14_may():
    period = resolve_period(tile("quarter_to_date"), MAY_14)
    assert days(period) == (date(2026, 4, 1), date(2026, 5, 14), date(2026, 1, 1), date(2026, 2, 14))
    assert (period.kind, period.every) == ("quarter to date", "")
    assert (period.label, period.previous_label) == ("1 April to 14 May 2026", "1 January to 14 February 2026")


# TC-021: the previous end is the same day one month or quarter back, held to that month's last day
@pytest.mark.parametrize("kind, as_of, expected", [
    ("month_to_date", date(2026, 3, 31), (date(2026, 3, 1), date(2026, 3, 31), date(2026, 2, 1), date(2026, 2, 28))),
    ("month_to_date", date(2026, 3, 30), (date(2026, 3, 1), date(2026, 3, 30), date(2026, 2, 1), date(2026, 2, 28))),
    ("month_to_date", date(2027, 1, 15), (date(2027, 1, 1), date(2027, 1, 15), date(2026, 12, 1), date(2026, 12, 15))),
    ("month_to_date", JANUARY_20, (date(2026, 1, 1), date(2026, 1, 20), date(2025, 12, 1), date(2025, 12, 20))),
    ("quarter_to_date", date(2026, 5, 31), (date(2026, 4, 1), date(2026, 5, 31), date(2026, 1, 1), date(2026, 2, 28))),
    ("quarter_to_date", APRIL_30, (date(2026, 4, 1), date(2026, 4, 30), date(2026, 1, 1), date(2026, 1, 30))),
    ("quarter_to_date", date(2027, 2, 3), (date(2027, 1, 1), date(2027, 2, 3), date(2026, 10, 1), date(2026, 11, 3))),
])
def test_a_to_date_period_is_compared_with_the_same_days_before(kind, as_of, expected):
    assert days(resolve_period(tile(kind), as_of)) == expected


# RA-2 (review CR-2): a to-date period that ends its month or quarter is compared with the whole one before
@pytest.mark.parametrize("kind, as_of, expected, before_label", [
    ("month_to_date", APRIL_30, (date(2026, 4, 1), date(2026, 4, 30), date(2026, 3, 1), date(2026, 3, 31)),
     "1 to 31 March 2026"),
    ("month_to_date", date(2024, 2, 29), (date(2024, 2, 1), date(2024, 2, 29), date(2024, 1, 1), date(2024, 1, 31)),
     "1 to 31 January 2024"),
    ("month_to_date", date(2026, 1, 31), (date(2026, 1, 1), date(2026, 1, 31), date(2025, 12, 1), date(2025, 12, 31)),
     "1 to 31 December 2025"),
    ("quarter_to_date", date(2026, 6, 30), (date(2026, 4, 1), date(2026, 6, 30), date(2026, 1, 1), date(2026, 3, 31)),
     "1 January to 31 March 2026"),
    ("quarter_to_date", date(2026, 12, 31),
     (date(2026, 10, 1), date(2026, 12, 31), date(2026, 7, 1), date(2026, 9, 30)), "1 July to 30 September 2026"),
])
def test_a_to_date_period_that_ends_its_month_or_quarter_is_compared_with_the_whole_one_before(kind, as_of, expected,
                                                                                              before_label):
    period = resolve_period(tile(kind), as_of)
    assert days(period) == expected and period.previous_label == before_label
    assert (period.kind, period.every) == (kind.replace("_", " "), "")


# RA-2: on every other day the same days before, as it was; a month's end is not a quarter's end
@pytest.mark.parametrize("kind, as_of, before_end", [
    ("month_to_date", date(2026, 4, 29), date(2026, 3, 29)),
    ("quarter_to_date", date(2026, 6, 29), date(2026, 3, 29)),
    ("quarter_to_date", APRIL_30, date(2026, 1, 30)),
    ("quarter_to_date", date(2026, 5, 31), date(2026, 2, 28)),
])
def test_a_to_date_period_that_does_not_end_its_month_or_quarter_keeps_the_same_days(kind, as_of, before_end):
    assert resolve_period(tile(kind), as_of).previous_end == before_end


# TC-021
@pytest.mark.parametrize("as_of, quarter, before", [
    (APRIL_30, (date(2026, 1, 1), date(2026, 3, 31)), (date(2025, 10, 1), date(2025, 12, 31))),
    (date(2026, 6, 30), (date(2026, 4, 1), date(2026, 6, 30)), (date(2026, 1, 1), date(2026, 3, 31))),
    (date(2026, 6, 29), (date(2026, 1, 1), date(2026, 3, 31)), (date(2025, 10, 1), date(2025, 12, 31))),
    (date(2027, 1, 5), (date(2026, 10, 1), date(2026, 12, 31)), (date(2026, 7, 1), date(2026, 9, 30))),
])
def test_a_quarter_is_complete_when_its_last_day_is_on_or_before_the_as_of_date(as_of, quarter, before):
    period = resolve_period(tile("last_complete_quarter"), as_of)
    assert (period.start, period.end) == quarter and (period.previous_start, period.previous_end) == before


# TC-021: labels that do not fit the common shapes
def test_labels_for_one_day_and_for_days_in_two_years():
    assert resolve_period(tile("month_to_date"), date(2026, 5, 1)).label == "1 May 2026"
    assert resolve_period(tile("quarter_to_date"), date(2027, 1, 14)).previous_label == "1 to 14 October 2026"
    assert resolve_period(tile(start="2025-12-15", end="2026-01-14"), MAY_14).label == (
        "15 December 2025 to 14 January 2026")
    assert resolve_period(tile("last_complete_quarter"), date(2027, 1, 5)).label == "October to December 2026"


# TC-022
def test_fixed_dates_of_exactly_one_month_are_compared_with_the_month_before():
    period = resolve_period(tile(start="2026-03-01", end="2026-03-31"), MAY_14)
    assert days(period) == (date(2026, 3, 1), date(2026, 3, 31), date(2026, 2, 1), date(2026, 2, 28))
    assert (period.kind, period.every) == ("fixed dates", "month")
    assert (period.label, period.previous_label) == ("March 2026", "February 2026")


# TC-022
def test_fixed_dates_of_exactly_one_quarter_are_compared_with_the_quarter_before():
    period = resolve_period(tile(start="2026-01-01", end="2026-03-31"), MAY_14)
    assert days(period) == (date(2026, 1, 1), date(2026, 3, 31), date(2025, 10, 1), date(2025, 12, 31))
    assert (period.kind, period.every) == ("fixed dates", "quarter")
    assert (period.label, period.previous_label) == ("January to March 2026", "October to December 2025")


# TC-022, D-9: any other range has nothing like it to be compared with
@pytest.mark.parametrize("start, end, label", [
    ("2026-03-01", "2026-03-15", "1 to 15 March 2026"),
    ("2026-02-01", "2026-03-31", "1 February to 31 March 2026"),
    ("2026-03-02", "2026-03-31", "2 to 31 March 2026"),
    ("2026-02-01", "2026-04-30", "1 February to 30 April 2026"),
])
def test_other_fixed_dates_have_no_previous_period(start, end, label):
    period = resolve_period(tile(start=start, end=end), MAY_14)
    assert days(period) == (date.fromisoformat(start), date.fromisoformat(end), None, None)
    assert (period.kind, period.every, period.label, period.previous_label) == ("fixed dates", "", label, "")


# TC-022: fixed dates do not move with the as-of date
def test_fixed_dates_are_the_same_at_any_as_of_date():
    march = tile(start="2026-03-01", end="2026-03-31")
    assert resolve_period(march, MAY_14) == resolve_period(march, APRIL_30)


def test_an_unknown_period_name_is_an_error():
    with pytest.raises(ValueError):
        resolve_period(tile("last_week"), MAY_14)


# TC-035: the dates alone; that such a tile reads "No complete month yet" is in test_dashboard_states.py
def test_before_the_first_month_ends_the_last_complete_period_lies_before_the_data():
    assert resolve_period(tile(), JANUARY_20).end == date(2025, 12, 31)
    assert resolve_period(tile("last_complete_quarter"), date(2026, 3, 15)).end == date(2025, 12, 31)
    assert resolve_period(tile(), date(2026, 2, 1)).start == date(2026, 1, 1)


# TC-024
def test_the_change_between_a_value_and_the_one_before():
    assert change_between(110, 100) == (10, 10.0)
    assert change_between(90.0, 120.0) == (-30.0, -25.0)
    # D-3: nothing is a percent of zero, as in the metric layer's own formula.
    assert change_between(5, 0) == (5, None)
    assert change_between(5, None) == (None, None)
    assert change_between(7.5, 7.5) == (0.0, 0.0)


# Review S-1: exact decimals are worked with like floats, and stay exact
def test_the_change_between_exact_decimal_values():
    assert change_between(Decimal("5.5"), Decimal("2")) == (Decimal("3.5"), Decimal("175"))
    assert change_between(Decimal("5.5"), Decimal("0")) == (Decimal("5.5"), None)
    assert change_between(Decimal("5.5"), None) == (None, None)
