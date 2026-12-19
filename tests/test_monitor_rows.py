"""The monitor finds its rows through the metric layer alone (monitor T-001).

TC-201 to TC-205, TC-209. Every expected number comes from `direct` (tests/dashboard_support.py), worked out
by the test itself, never from monitor code (I-13).
"""

import ast
from datetime import date
from pathlib import Path

import pytest

from harness.config import Limits
from harness.dashboard_periods import last_complete_month, resolve_period
from harness.dashboard_tiles import Tile
from harness.metric_query import run_metric
from harness.monitor_rows import find_rows
from harness.monitor_settings import MonitorSettings
from harness.sql_runner import connect
from tests.dashboard_support import APRIL_30, MAY_14, REPO
from tests.monitor_support import (APRIL_15, DEFAULTS, METRICS, MONTHS, april_15_lake,  # noqa: F401
                                   expected_candidates, month_values)

AS_OF_DATES = (APRIL_15, APRIL_30, MAY_14)


@pytest.fixture(scope="module")
def lakes(april_15_lake, curated_lake):  # noqa: F811
    return {APRIL_15: april_15_lake, **curated_lake}


def runner(con, as_of: date, calls=None):
    def run(request):
        if calls is not None:
            calls.append(request)
        return run_metric(con, request, METRICS, as_of, Limits())
    return run


def found_on(lakes, as_of: date, settings=None, calls=None):
    con = connect(lakes[as_of])
    try:
        return find_rows(runner(con, as_of, calls), METRICS, last_complete_month(as_of), settings or MonitorSettings())
    finally:
        con.close()


def key(row) -> tuple:
    return row.metric, row.slice, row.value_of_slice


# TC-201 (R-002, D-3, P-3)
@pytest.mark.parametrize("as_of, months", [
    (date(2026, 4, 15), ((2026, 3, 1), (2026, 3, 31), (2026, 2, 1), (2026, 2, 28))),
    (date(2026, 4, 30), ((2026, 4, 1), (2026, 4, 30), (2026, 3, 1), (2026, 3, 31))),
    (date(2026, 5, 14), ((2026, 4, 1), (2026, 4, 30), (2026, 3, 1), (2026, 3, 31))),
    (date(2026, 4, 29), ((2026, 3, 1), (2026, 3, 31), (2026, 2, 1), (2026, 2, 28))),
    (date(2027, 1, 31), ((2027, 1, 1), (2027, 1, 31), (2026, 12, 1), (2026, 12, 31))),
    (date(2027, 1, 30), ((2026, 12, 1), (2026, 12, 31), (2026, 11, 1), (2026, 11, 30)))])
def test_tc201_last_complete_month_is_the_tiles_rule(as_of, months):
    period = last_complete_month(as_of)
    assert (period.start, period.end, period.previous_start, period.previous_end) == tuple(date(*day) for day in months)
    assert period == resolve_period(Tile(key="t", metric="net_revenue", title="Net revenue"), as_of)


# TC-202 (R-004, DA-2)
@pytest.mark.parametrize("as_of", AS_OF_DATES)
def test_tc202_every_saved_number_equals_the_metric_layers(lakes, as_of):
    found = found_on(lakes, as_of)
    con = connect(lakes[as_of])
    try:
        for row in found.rows:
            months = month_values(con, as_of, row.metric, row.slice)[row.value_of_slice]
            previous = months["previous"]["value"]
            value = months["value"]["value"] if "value" in months else None
            assert (row.previous_value, row.value) == (previous, value)
            assert row.change == pytest.approx((value or 0) - previous, rel=1e-12)
            assert row.percent_change == pytest.approx(100 * ((value or 0) - previous) / previous, rel=1e-12)
        if as_of == APRIL_15:
            germany = month_values(con, as_of, "net_revenue", "country")["DE"]
    finally:
        con.close()
    if as_of == APRIL_15:
        (row,) = [row for row in found.rows if key(row) == ("net_revenue", "country", "DE")]
        assert (row.previous_value, row.value) == (germany["previous"]["value"], germany["value"]["value"])
        assert len(found.rows) == 10
        assert max(sum(row.metric == name for row in found.rows) for name in METRICS) <= 3


# TC-203 (R-002, D-2, P-9)
def test_tc203_one_request_per_metric_and_per_allowed_slice(lakes):
    calls = []
    found_on(lakes, APRIL_15, calls=calls)
    assert len(calls) == sum(1 + len(metric.slice_by) for metric in METRICS.values())
    previous_start, _, end = MONTHS[APRIL_15]
    for request in calls:
        assert set(request) <= {"metric", "from", "to", "every", "slice_by"}
        assert request["every"] == "month" and "compare" not in request
        assert (request["from"], request["to"]) == (previous_start.isoformat(), end.isoformat())
        assert len(request.get("slice_by", ["one"])) == 1
    asked = {(request["metric"], tuple(request.get("slice_by", ()))) for request in calls}
    assert asked == {(name, slices) for name, metric in METRICS.items()
                     for slices in [()] + [(one,) for one in metric.slice_by]}


# TC-204 (DA-1, D-4, D-5, ADR 0008)
@pytest.mark.parametrize("as_of", (APRIL_15, MAY_14))
def test_tc204_share_and_weight_and_order(lakes, as_of):
    found = found_on(lakes, as_of)
    con = connect(lakes[as_of])
    try:
        expected = {key_of(row): row for row in expected_candidates(con, as_of)}
    finally:
        con.close()
    for row in found.rows:
        assert row.share == pytest.approx(expected[key(row)]["share"], rel=1e-12)
        assert row.weight == pytest.approx(expected[key(row)]["weight"], rel=1e-12)
        assert row.share == 1 if not row.slice else row.share < 1
    weights = [row.weight for row in found.rows]
    assert weights == sorted(weights, reverse=True)


def key_of(row: dict) -> tuple:
    return row["metric"], row["slice"], row["value_of_slice"]


# TC-205 (R-003, D-7)
def test_tc205_defaults_caps_and_a_threshold_nothing_reaches(lakes):
    con = connect(lakes[APRIL_15])
    try:
        expected = expected_candidates(con, APRIL_15)
    finally:
        con.close()
    found = found_on(lakes, APRIL_15)
    assert found.candidates == len(expected)
    assert len(found.rows) == 10
    assert max(sum(row.metric == name for row in found.rows) for name in METRICS) <= 3
    heaviest = sorted(expected, key=lambda row: -row["weight"])
    assert key(found.rows[0]) == key_of(heaviest[0])

    four = found_on(lakes, APRIL_15, MonitorSettings(max_rows=4, rows_per_metric=1))
    assert len(four.rows) == 4 and len({row.metric for row in four.rows}) == 4

    none = found_on(lakes, APRIL_15, MonitorSettings(threshold_percent=1000, threshold_points=100))
    assert none.rows == [] and none.candidates == 0


def test_tc205_the_default_settings_are_the_designs():
    settings = MonitorSettings()
    assert {name: getattr(settings, name) for name in DEFAULTS} == DEFAULTS


def test_tc205_every_row_starts_not_explained(lakes):
    assert {row.why.state for row in found_on(lakes, APRIL_15).rows} == {"not_explained"}


MONITOR_FILES = sorted((REPO / "harness").glob("monitor*.py"))
ALLOWED_TOP = {"duckdb", "harness"}


def imported(tree) -> set:
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


# TC-209 (D-1, ADR 0005, SA-3, I-3, LLM05)
def test_tc209_new_modules_write_no_query_and_import_only_what_they_may():
    import sys

    names = {path.name for path in MONITOR_FILES}
    assert {"monitor.py", "monitor_rows.py", "monitor_settings.py", "monitor_shape.py", "monitor_file.py"} <= names
    for path in MONITOR_FILES:
        text = path.read_text(encoding="utf-8")
        assert "select" not in text.lower(), path.name
        assert "duckdb.connect" not in text, path.name
        assert len(text.splitlines()) <= 300, path.name
        for module in imported(ast.parse(text)):
            top = module.split(".")[0]
            assert top in ALLOWED_TOP or top in sys.stdlib_module_names, (path.name, module)
        if path.name in ("monitor_shape.py", "monitor_file.py"):
            forbidden = {"harness.app", "harness.loop", "harness.tools", "harness.models"}
            assert not {module for module in imported(ast.parse(text)) if module in forbidden
                        or any(module.startswith(name + ".") for name in forbidden)}, path.name
    assert len((REPO / "harness" / "__main__.py").read_text(encoding="utf-8").splitlines()) <= 300


def test_tc209_the_finder_imports_no_metric_query():
    tree = ast.parse(Path(REPO / "harness" / "monitor_rows.py").read_text(encoding="utf-8"))
    assert "harness.metric_query" not in imported(tree)
    assert not any(isinstance(node, ast.Name) and node.id == "open" for node in ast.walk(tree))
