"""The monitor finds its rows through the metric layer alone (monitor T-001).

TC-201 to TC-205, TC-209. Every expected number comes from `direct` (tests/dashboard_support.py), worked out
by the test itself, never from monitor code (I-13).
"""

import ast
import json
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
from tests.dashboard_support import APRIL_30, MAY_14, REPO, run_command
from tests.dashboard_trend_support import june_lake  # noqa: F401
from tests.monitor_support import (APRIL_15, DEFAULTS, METRICS, MONTHS, SMALL_AS_OF, april_15_lake,  # noqa: F401
                                   expected_candidates, expected_new_values, monitor_project, month_values,
                                   small_lake)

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


# --- monitor T-002: the edges of the rule (P-10), on the small hand-built lake and the real ones ---

WIDE = MonitorSettings(max_rows=50, rows_per_metric=10)


def small_found(lake_path, settings=WIDE):
    con = connect(lake_path)
    try:
        return find_rows(runner(con, SMALL_AS_OF), METRICS, last_complete_month(SMALL_AS_OF), settings)
    finally:
        con.close()


def orders_of(month: str, channel: str, country: str, amounts) -> list:
    """One order per (gross, refunded) pair, on the 10th of the month."""
    return [(f"{month}-10", channel, country, gross, refunded) for gross, refunded in amounts]


# TC-213 (D-5)
def test_tc213_the_size_rule_on_both_sides_of_five_percent(tmp_path):
    orders = (orders_of("2026-01", "web", "DE", [(450, 5), (450, 5)]) + orders_of("2026-02", "web", "DE", [(450, 5), (450, 5)])
              + orders_of("2026-01", "under", "DE", [(48, 1)]) + orders_of("2026-02", "under", "DE", [(200, 100)])
              + orders_of("2026-01", "over", "DE", [(52, 1)]) + orders_of("2026-02", "over", "DE", [(200, 100)]))
    lake = small_lake(tmp_path / "lake", SMALL_AS_OF, orders)
    found = small_found(lake)
    con = connect(lake)
    try:
        gross = month_values(con, SMALL_AS_OF, "gross_revenue", "channel")
        whole = month_values(con, SMALL_AS_OF, "gross_revenue")[""]["previous"]["value"]
    finally:
        con.close()
    assert 100 * gross["under"]["previous"]["value"] / whole < 5 < 100 * gross["over"]["previous"]["value"] / whole
    by_key = {key(row): row for row in found.rows}
    assert not [row for row in found.rows if row.value_of_slice == "under" and row.metric in ("gross_revenue", "refund_rate")]
    for name in ("gross_revenue", "refund_rate"):
        row = by_key[(name, "channel", "over")]
        assert row.share == pytest.approx(gross["over"]["previous"]["value"] / whole, rel=1e-12)


# TC-214 (DA-3, D-6, UF-210)
def test_tc214_vanished_new_and_zero_before(tmp_path):
    orders = (orders_of("2026-01", "web", "DE", [(400, 10)]) + orders_of("2026-02", "web", "DE", [(400, 10)])
              + orders_of("2026-01", "web", "GONE", [(300, 30)])
              + orders_of("2026-02", "web", "NEW", [(250, 5)])
              + orders_of("2026-01", "web", "ZERO", [(300, 0)]) + orders_of("2026-02", "web", "ZERO", [(300, 60)])
              + [("2026-01-12", "web", "DE", 50, 0, "cancelled"), ("2026-02-12", "web", "DE", 50, 0, "cancelled")])
    lake = small_lake(tmp_path / "lake", SMALL_AS_OF, orders)
    found = small_found(lake)
    con = connect(lake)
    try:
        expected = {key_of(row): row for row in expected_candidates(con, SMALL_AS_OF, {**DEFAULTS, **vars(WIDE)})}
        new_values = expected_new_values(con, SMALL_AS_OF)
    finally:
        con.close()
    gone = [row for row in found.rows if row.value_of_slice == "GONE"]
    assert gone and {row.metric for row in gone} <= {name for name, metric in METRICS.items() if not metric.is_ratio}
    assert "refund_rate" not in {row.metric for row in gone}
    for row in gone:
        assert row.value is None and row.percent_change == -100
        assert row.weight == pytest.approx(100 * expected[key(row)]["share"], rel=1e-12)
    assert not [row for row in found.rows if row.value_of_slice == "NEW"]
    assert ("refund_amount", "country", "ZERO") not in {key(row) for row in found.rows}
    assert found.new_values_left_out == new_values > 0
    assert {key(row) for row in found.rows} == set(expected)


# Carried from T-001 by the arbiter (A-1, item 2): a whole metric with nothing, or zero, the month before.
@pytest.mark.parametrize("whole", [None, 0.0])
def test_a_whole_metric_with_no_amount_the_month_before_weighs_no_slice(whole):
    from tests.dashboard_trend_support import monthly_result  # noqa: F401  (the hand-built answer's shape)
    from harness.sql_runner import QueryResult

    period = last_complete_month(SMALL_AS_OF)

    def run(request):
        if request["metric"] != "net_revenue":
            return QueryResult("q", ["period", "value"], [], False, 0.0)
        if "slice_by" not in request:
            rows = [] if whole is None else [(period.previous_start, whole), (period.start, 10.0)]
            return QueryResult("q", ["period", "value"], rows, False, 0.0)
        name = request["slice_by"][0]
        return QueryResult("q", ["period", name, "value"],
                           [(period.previous_start, "A", 50.0), (period.previous_start, "B", -50.0),
                            (period.start, "A", 100.0), (period.start, "B", -90.0)], False, 0.0)

    found = find_rows(run, METRICS, period, WIDE)
    assert [row for row in found.rows if row.slice] == []


# TC-215 (D-6)
def test_tc215_a_vanished_value_on_the_real_lake(lakes):
    con = connect(lakes[MAY_14])
    try:
        candidates = expected_candidates(con, MAY_14)
    finally:
        con.close()
    con = connect(lakes[APRIL_15])
    try:
        new_values = expected_new_values(con, APRIL_15)
    finally:
        con.close()
    vanished = [row for row in candidates if row["value"] is None]
    assert vanished
    found = found_on(lakes, MAY_14, MonitorSettings(max_rows=50, rows_per_metric=10))
    kept = {key(row): row for row in found.rows}
    heaviest = max(vanished, key=lambda row: row["weight"])
    assert kept[key_of(heaviest)].percent_change == -100 and kept[key_of(heaviest)].value is None
    assert found_on(lakes, APRIL_15).new_values_left_out == new_values


# TC-216 (P-10 c, UF-209)
def test_tc216_an_incomplete_month_stops_the_command(tmp_path, june_lake, monkeypatch, capsys):
    from harness.metric_data import arrival_gap

    config_file = monitor_project(tmp_path / "project", june_lake.parent.parent)
    con = connect(june_lake)
    try:
        request = {"metric": "net_revenue", "from": "2026-04-01", "to": "2026-05-31", "every": "month"}
        _, sentence = arrival_gap(con, request, METRICS["net_revenue"], METRICS)
    finally:
        con.close()
    assert sentence
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-06-15") == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and "Traceback" not in captured.err
    assert sentence in captured.err
    assert not (tmp_path / "project" / "monitor").exists()


# TC-217 (P-10 d, UF-209)
@pytest.mark.parametrize("as_of", [date(2026, 2, 10), date(2026, 1, 20)])
def test_tc217_a_month_before_the_first_day_of_data_stops_the_command(tmp_path, monkeypatch, capsys, as_of):
    lake = small_lake(tmp_path / "lake", as_of, orders_of("2026-01", "web", "DE", [(100, 1)]))
    config_file = monitor_project(tmp_path / "project", lake.parent.parent)
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain",
                       "--as-of", as_of.isoformat()) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1
    assert "is before the first day of data, 2026-01-01." in captured.err
    assert not (tmp_path / "project" / "monitor").exists()


# TC-218 (P-10 f, SA-3)
def test_tc218_a_value_that_is_not_plain_text_is_saved_cleaned_and_cut(tmp_path, monkeypatch, capsys):
    odd = ["x" * 100, "two\nlines", "<b>bold</b>"]
    orders = orders_of("2026-01", "web", "DE", [(500, 1)]) + orders_of("2026-02", "web", "DE", [(500, 1)])
    for number, channel in enumerate(odd, start=1):
        orders += orders_of("2026-01", channel, "DE", [(100 * number, 1)])
        orders += orders_of("2026-02", channel, "DE", [(400 * number, 1)])
    lake = small_lake(tmp_path / "lake", SMALL_AS_OF, orders)
    config_file = monitor_project(tmp_path / "project", lake.parent.parent)
    (tmp_path / "project" / "dashboard.toml").write_text("[monitor]\nmax_rows = 50\nrows_per_metric = 10\n")
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain",
                       "--as-of", SMALL_AS_OF.isoformat()) == 0
    printed = capsys.readouterr().out
    assert all(line.isprintable() for line in printed.splitlines())
    saved = json.loads((tmp_path / "project" / "monitor" / "as_of=2026-03-10.json").read_text(encoding="utf-8"))
    rows = [row for row in saved["rows"] if row["metric"] == "gross_revenue" and row["slice"] == "channel"]
    con = connect(lake)
    try:
        months = month_values(con, SMALL_AS_OF, "gross_revenue", "channel")
    finally:
        con.close()
    for channel in odd:
        (row,) = [row for row in rows if row["previous_value"] == months[channel]["previous"]["value"]]
        assert row["value"] == months[channel]["value"]["value"]
        assert row["value_of_slice"].isprintable() and len(row["value_of_slice"]) <= 80
        assert row["value_of_slice"].startswith(channel[:3])


# Carried from T-001 by the arbiter (A-1, item 3): a number JSON cannot hold leaves no traceback.
def test_a_non_finite_number_is_exit_1_and_nothing_is_saved(tmp_path, april_15_lake, monkeypatch, capsys):  # noqa: F811
    from harness import metric_query

    real = metric_query.run_metric

    def run(con, request, metrics, as_of, limits):
        result = real(con, request, metrics, as_of, limits)
        if request["metric"] == "net_revenue" and "slice_by" not in request:
            result.rows = [(*row[:-1], float("inf")) if row[0] == date(2026, 3, 1) else row for row in result.rows]
        return result
    config_file = monitor_project(tmp_path / "project", april_15_lake.parent.parent)
    monkeypatch.setattr("harness.metric_query.run_metric", run)
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15") == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and "Traceback" not in captured.err
    assert captured.err.startswith("pydantic_agent: error:")
    folder = tmp_path / "project" / "monitor"
    assert not folder.exists() or list(folder.iterdir()) == []
