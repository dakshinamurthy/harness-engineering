"""What the curated file holds for a metric request: the values a slice takes and the last day rows arrived.

A request can name only allowed things and still ask for data that is not there: a `where` value the
slice never takes (docs/issues/0002) or days after the last arrival (docs/issues/0003). Both are answered
here in one line, like the refusals of metric_query. The only text this module puts into SQL is a name
from the two maps below; the model's values are compared in Python and never reach SQL.
"""

from datetime import date

import duckdb

from harness.metrics import Metric

MAX_VALUES_LISTED = 20  # a slice with more values names this many and counts the rest (issue 0002)
SHOWN_CHARACTERS = 60

# Slice name -> the curated view whose column of that name lists its values. Both fact views carry
# their order's channel, so fact_orders lists it for either (metric_query.SLICES holds the joins).
VALUE_VIEWS = {
    "region": "dim_customer",
    "country": "dim_customer",
    "segment": "dim_customer",
    "channel": "fact_orders",
    "category": "dim_product",
}
# Fact view -> the source table whose row in the freshness view gives its last arrival day.
SOURCE_TABLES = {"fact_orders": "orders", "fact_order_lines": "order_lines"}


def value_problem(con: duckdb.DuckDBPyConnection, where: dict) -> str:
    """One line naming the first `where` value its slice does not hold, with the values it does; else ""."""
    for name, wanted in where.items():
        held = _slice_values(con, name)
        unknown = [value for value in ([wanted] if isinstance(wanted, str) else wanted) if value not in held]
        if unknown:
            return f"{name} has no value {show(unknown[0])}. Values: {_listed(held)}."
    return ""


def arrival_gap(con: duckdb.DuckDBPyConnection, request: dict, metric: Metric,
                metrics: dict[str, Metric]) -> tuple[str, str]:
    """(refusal, warning) for a period past the last arrival day of the metric's table; "" for each that does not apply.

    A period wholly after that day is refused, as one past the as-of date is; one that straddles it
    keeps its rows and is warned that it is incomplete (issue 0003).
    """
    # A ratio has no table of its own; its parts are counted over the same days, so the denominator's serves.
    source = SOURCE_TABLES[metric.table or metrics[metric.denominator].table]
    last = last_arrival(con, source)
    if last is None:
        # Nothing has arrived at all, so there is no day to name; the empty result carries its own warning.
        return "", ""
    start, end = date.fromisoformat(request["from"]), date.fromisoformat(request["to"])
    nothing_after = f"No {source.replace('_', ' ')} have arrived after {last}"
    if start > last:
        return f"{nothing_after}; the request starts on {start}.", ""
    if end > last:
        return "", f"{nothing_after}; the period to {end} is incomplete."
    return "", ""


def last_arrival(con: duckdb.DuckDBPyConnection, source: str) -> date | None:
    """The last day rows of a source table arrived, or None when none has.

    `source` is a name from SOURCE_TABLES, never a user's text; public so the dashboard's header
    reads the day here and writes no SQL of its own (dashboard-tile D-15).
    """
    found = con.execute("SELECT latest_arrival FROM freshness WHERE table_name = ?", [source]).fetchone()
    return found[0] if found else None


def show(value, quoted: bool = True) -> str:
    """The model's value for an error message, cut short so a huge value cannot flood the context."""
    text = repr(value) if quoted else str(value)
    return text if len(text) <= SHOWN_CHARACTERS else text[: SHOWN_CHARACTERS - 3] + "..."


def _slice_values(con: duckdb.DuckDBPyConnection, name: str) -> list:
    rows = con.execute(f"SELECT DISTINCT {name} FROM {VALUE_VIEWS[name]} WHERE {name} IS NOT NULL ORDER BY 1")
    return [row[0] for row in rows.fetchall()]


def _listed(values: list) -> str:
    more = len(values) - MAX_VALUES_LISTED
    return ", ".join(values[:MAX_VALUES_LISTED]) + (f" and {more} more" if more > 0 else "")
