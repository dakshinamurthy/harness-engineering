"""Shared pieces for the monitor's tests: the mid-April lake, a project folder, and the test's own row rule.

test-plan.md, "How the tests are set up". Expected numbers come from `direct` (the metric layer's own answer),
never from monitor code. `tests/conftest.py` is not edited (plan P-11): the 2026-04-15 lake lives here.
Importing `tests.dashboard_support` imports `tests.pydantic_support`, which keeps a real model from being called.
"""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from harness.lake import build_lake
from tests.dashboard_support import METRICS, PROFILE, PROJECT_METRICS, UNSET_KEY, direct  # noqa: F401

APRIL_15 = date(2026, 4, 15)
# The two months each as-of date compares (D-3): written out by the test, never taken from monitor code.
MONTHS = {date(2026, 4, 15): (date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)),
          date(2026, 4, 30): (date(2026, 3, 1), date(2026, 4, 1), date(2026, 4, 30)),
          date(2026, 5, 14): (date(2026, 3, 1), date(2026, 4, 1), date(2026, 4, 30)),
          # The small hand-built lakes of T-002: February 2026 against January.
          date(2026, 3, 10): (date(2026, 1, 1), date(2026, 2, 1), date(2026, 2, 28))}
SMALL_AS_OF = date(2026, 3, 10)
# The design's default settings (D-7), written out so a changed default in code is caught.
DEFAULTS = {"threshold_percent": 10, "threshold_points": 1, "min_share_percent": 5,
            "rows_per_metric": 3, "max_rows": 10, "explain_rows": 5}

_BUILT = {}


@pytest.fixture(scope="session")
def april_15_lake(tmp_path_factory) -> Path:
    """The curated file as of 2026-04-15, in its own lake folder, built once per test run (plan P-11)."""
    if "april_15" not in _BUILT:
        _BUILT["april_15"] = build_lake(tmp_path_factory.mktemp("april_15_lake_parent") / "lake", APRIL_15)
    return _BUILT["april_15"]


def monitor_project(folder: Path, lake_root: Path, tiles_text=None, key=None) -> Path:
    """A project folder that reads the lake at `lake_root`; returns its harness.toml.

    The default profile reads its key from a variable no test sets; `key` gives a profile that can load.
    """
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metrics.toml").write_text(PROJECT_METRICS.read_text())
    if tiles_text is not None:
        (folder / "dashboard.toml").write_text(tiles_text, encoding="utf-8")
    profile = PROFILE if key is None else PROFILE.replace(f'api_key_env = "{UNSET_KEY}"', f'api_key = "{key}"')
    config_file = folder / "harness.toml"
    config_file.write_text(f'{profile}[lake]\nroot = "{lake_root}"\n')
    return config_file


def month_values(con, as_of: date, metric: str, slice_name: str = "") -> dict:
    """{slice value or "": {"previous": row, "value": row}} from `direct`, each row a dict by column name."""
    previous_start, start, end = MONTHS[as_of]
    request = {"metric": metric, "from": previous_start.isoformat(), "to": end.isoformat(), "every": "month"}
    if slice_name:
        request["slice_by"] = [slice_name]
    result = direct(con, request, as_of)
    found = {}
    for row in result.rows:
        named = dict(zip(result.columns, row))
        key = named[slice_name] if slice_name else ""
        which = "previous" if named["period"] == previous_start else "value"
        found.setdefault(key, {})[which] = named
    return found


def expected_candidates(con, as_of: date, settings: dict = DEFAULTS) -> list:
    """The test's own list of changes that pass the threshold and the size rule, each with its share and weight.

    Worked out from `direct` alone, as D-4 to D-7 word the rule: a whole metric's share is 1; a slice's is its
    amount the month before over the whole metric's (for a ratio, the `denominator` columns, P-9). A row whose
    month before is missing or zero is new and left out; a ratio's vanished value is left out (P-10 a).
    """
    found = []
    for name, metric in METRICS.items():
        whole = month_values(con, as_of, name)[""]["previous"]
        for slice_name in ("",) + metric.slice_by:
            for value_of_slice, months in month_values(con, as_of, name, slice_name).items():
                row = _expected_row(metric, whole, months, slice_name, settings)
                if row:
                    found.append({"metric": name, "slice": slice_name, "value_of_slice": value_of_slice, **row})
    return found


def _expected_row(metric, whole: dict, months: dict, slice_name: str, settings: dict):
    previous = (months.get("previous") or {}).get("value")
    value = (months.get("value") or {}).get("value")
    if not previous or (value is None and metric.is_ratio):
        return None
    part = "denominator" if metric.is_ratio else "value"
    share = months["previous"][part] / whole[part] if slice_name else 1
    if slice_name and 100 * share < settings["min_share_percent"]:
        return None
    change = (value or 0) - previous
    size = abs(change) if metric.unit == "percent" else abs(100 * change / previous)
    limit = settings["threshold_points"] if metric.unit == "percent" else settings["threshold_percent"]
    if size < limit:
        return None
    return {"previous_value": previous, "value": value, "share": share, "weight": size * share}


def small_lake(lake_root: Path, as_of: date, orders: list) -> Path:
    """A hand-built curated file at <lake_root>/curated/as_of=DATE.duckdb (test-plan "A small hand-built lake").

    Plain tables named and shaped as the curated views the metric layer reads. Each order is
    (order_date, channel, country, gross_amount, refunded_amount) with an optional status (completed by
    default); it has one customer of its own and one line of one unit. Rows arrived up to `as_of`.
    """
    path = lake_root / "curated" / f"as_of={as_of.isoformat()}.duckdb"
    path.parent.mkdir(parents=True)
    con = duckdb.connect(str(path))
    try:
        for statement in _SMALL_TABLES:
            con.execute(statement)
        con.execute("INSERT INTO dim_product VALUES (1, 'thing', 'general', 1.0)")
        for number, order in enumerate(orders, start=1):
            day, channel, country, gross, refunded, *rest = order
            status = rest[0] if rest else "completed"
            con.execute("INSERT INTO dim_customer VALUES (?, ?, ?, 'Europe', 'consumer')", [number, f"c{number}", country])
            con.execute("INSERT INTO fact_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [number, number, day, channel, status, gross, refunded, gross - refunded])
            con.execute("INSERT INTO fact_order_lines VALUES (?, ?, 1, 1, ?, ?, ?, ?, ?, ?)",
                        [number, number, gross, gross, day, status, channel, number])
        con.execute("INSERT INTO freshness VALUES ('orders', ?, ?), ('order_lines', ?, ?)",
                    [as_of, len(orders), as_of, len(orders)])
    finally:
        con.close()
    return path


_SMALL_TABLES = (
    "CREATE TABLE dim_customer (customer_id INTEGER, name VARCHAR, country VARCHAR, region VARCHAR, segment VARCHAR)",
    "CREATE TABLE dim_product (product_id INTEGER, name VARCHAR, category VARCHAR, list_price DOUBLE)",
    "CREATE TABLE fact_orders (order_id INTEGER, customer_id INTEGER, order_date DATE, channel VARCHAR, "
    "status VARCHAR, gross_amount DOUBLE, refunded_amount DOUBLE, net_amount DOUBLE)",
    "CREATE TABLE fact_order_lines (order_line_id INTEGER, order_id INTEGER, product_id INTEGER, quantity INTEGER, "
    "unit_price DOUBLE, line_revenue DOUBLE, order_date DATE, status VARCHAR, channel VARCHAR, customer_id INTEGER)",
    "CREATE TABLE freshness (table_name VARCHAR, latest_arrival DATE, row_count BIGINT)",
)


def expected_new_values(con, as_of: date) -> int:
    """The test's own count of values with no number, or zero, the month before and a number now (D-6)."""
    count = 0
    for name, metric in METRICS.items():
        for slice_name in ("",) + metric.slice_by:
            for months in month_values(con, as_of, name, slice_name).values():
                previous = (months.get("previous") or {}).get("value")
                value = (months.get("value") or {}).get("value")
                count += bool(not previous and value)
    return count
