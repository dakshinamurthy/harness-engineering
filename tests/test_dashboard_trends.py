"""A trend for every tile with a number, and the line the command prints (chart-output T-001).

E2E-101, E2E-102, TC-101 to TC-111, TC-SEC-14 to TC-SEC-16. Expected numbers come from a direct run_metric
call (tests.dashboard_support.direct); expected dates and words are written by hand from the design.
"""

import ast
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

import harness.dashboard
import harness.dashboard_tiles
import harness.dashboard_trends
from harness.config import Limits
from harness.dashboard import BuildContext, Dashboard, TileResult, build_dashboard, trend_failure_count
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period, last_complete_start, short_month_label
from harness.dashboard_tiles import Tile, load_tiles
from harness.dashboard_trends import TOO_LARGE, Trend, TrendPoint, open_month, tile_trend, trend_months
from harness.sql_runner import QueryRejected, connect
from tests.dashboard_support import (APRIL_30, JANUARY_20, MAY_14, METRICS, REPO, UNSET_KEY, built_page,
                                     dashboard_project, direct, read_page, run_command)
from tests.dashboard_support import january_lake  # noqa: F401  (a fixture, used by name)
from tests.dashboard_trend_support import (SAMPLE_MONTHS, SAMPLE_RANGE, answering, failing_trends, monthly_result,
                                           raising, recording_trends)

JAN, FEB, MAR, APR = SAMPLE_MONTHS
APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
AUTOMATIC = load_tiles(Path("no-such-file"), METRICS)
EMEA = Tile(key="entry 1", title="Net revenue, EMEA", metric="net_revenue", where={"region": "EMEA"},
            source="dashboard.toml")
NET = Tile(key="net_revenue", title="Net revenue", metric="net_revenue")
FOUR_VALUES = [(JAN, 1.0), (FEB, 2.0), (MAR, 3.0), (APR, 4.0)]


@pytest.fixture
def curated(curated_lake):
    """A read-only connection per as-of date."""
    opened = {}

    def open_for(day: date):
        if day not in opened:
            opened[day] = connect(curated_lake[day])
        return opened[day]

    yield open_for
    for connection in opened.values():
        connection.close()


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


def a_tile(metric: str, period: str = "last_complete_month", **more) -> Tile:
    title = more.pop("title", f"{metric} {period}")
    return Tile(key=title, title=title, metric=metric, period=period, source="dashboard.toml", **more)


def built(con, tiles, as_of, limits=None) -> Dashboard:
    context = BuildContext(as_of, limits or Limits(), f"as_of={as_of}.duckdb")
    return build_dashboard(con, list(tiles), METRICS, context)


def trend_request(tile: Tile) -> dict:
    """The monthly request D-7 gives a tile on the sample data, written out by hand."""
    request = {"metric": tile.metric, **SAMPLE_RANGE}
    return {**request, "where": tile.where} if tile.where else request


def values(trend: Trend) -> list:
    return [point.value for point in trend.points]


def kept(result: TileResult) -> tuple:
    """What a trend may never change (R-008)."""
    return (result.tile, result.status, result.value, result.change, result.percent_change, result.rank,
            result.message, [query.sql for query in result.queries])


def run_dashboard(monkeypatch, capsys, project):
    """Run the command as of 2026-05-14: exit code, stdout lines, stderr lines, the cards of the page."""
    code = run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14")
    printed = capsys.readouterr()
    tiles = read_page(built_page(project, MAY_14).read_text(encoding="utf-8")).tiles
    return code, printed.out.splitlines(), printed.err.splitlines(), tiles


# TC-101
@pytest.mark.parametrize("as_of, months, still_open", [
    (JANUARY_20, (), date(2026, 1, 1)),
    (date(2026, 2, 10), (JAN,), date(2026, 2, 1)),
    (date(2026, 4, 16), (JAN, FEB, MAR), APR),
    (APRIL_30, (JAN, FEB, MAR, APR), None),
    (MAY_14, (JAN, FEB, MAR, APR), date(2026, 5, 1)),
    (date(2027, 3, 10), (*(date(2026, month, 1) for month in range(3, 13)), date(2027, 1, 1), date(2027, 2, 1)),
     date(2027, 3, 1)),
])
def test_the_range_is_the_complete_months_up_to_twelve_and_never_before_the_data(as_of, months, still_open):
    assert trend_months(as_of) == months and len(months) <= 12
    assert all(month >= date(2026, 1, 1) for month in trend_months(as_of))
    assert open_month(as_of) == still_open


# TC-101, D-7: the request the range gives
@pytest.mark.parametrize("as_of, tile, request_", [
    (date(2027, 3, 10), NET, {"metric": "net_revenue", "from": "2026-03-01", "to": "2027-02-28", "every": "month"}),
    (date(2026, 4, 16), EMEA, {"metric": "net_revenue", "from": "2026-01-01", "to": "2026-03-31", "every": "month",
                               "where": {"region": "EMEA"}}),
])
def test_the_request_runs_from_the_first_month_to_the_last_day_of_the_last(as_of, tile, request_):
    run, requests = answering(monthly_result([]))
    tile_trend(run, tile, as_of)
    assert requests == [request_]


# TC-102
@pytest.mark.parametrize("as_of, still_open", [(MAY_14, date(2026, 5, 1)), (APRIL_30, None)])
def test_every_point_equals_the_metric_layer(curated, as_of, still_open):
    con = curated(as_of)
    results = built(con, [*AUTOMATIC, EMEA], as_of).results
    assert len(results) == 12
    for result in results:
        expected = direct(con, trend_request(result.tile), as_of)
        by_month = {row[expected.columns.index("period")]: row[expected.columns.index("value")]
                    for row in expected.rows}
        assert list(by_month) == list(SAMPLE_MONTHS) and None not in by_month.values()
        trend = result.trend
        assert trend.status == "drawn" and trend.open_month == still_open and trend.message == ""
        assert [(point.month, point.value) for point in trend.points] == list(by_month.items())
        assert all(type(point) is TrendPoint for point in trend.points)
        assert (trend.query.sql, trend.query.params) == (expected.sql, expected.params)


# TC-102: the late refunds move April's point between the two dates, as they move the metric layer's
def test_aprils_net_revenue_point_differs_between_the_two_dates(curated):
    points, answers = [], []
    for as_of in (APRIL_30, MAY_14):
        (result,) = built(curated(as_of), [NET], as_of).results
        points.append(result.trend.points[-1].value)
        answers.append(direct(curated(as_of), trend_request(NET), as_of).rows[-1][1])
    assert points == answers and points[0] != points[1]


# TC-103
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_the_last_point_of_a_last_complete_month_tile_is_its_headline_value(curated, as_of):
    for result in built(curated(as_of), [*AUTOMATIC, EMEA], as_of).results:
        assert result.tile.period == "last_complete_month" and result.value is not None
        assert result.trend.points[-1].month == APR and result.trend.points[-1].value == result.value


# TC-104
@pytest.mark.parametrize("rows", [[(JAN, 1.0), (MAR, 3.0), (APR, 4.0)],
                                  [(JAN, 1.0), (FEB, None), (MAR, 3.0), (APR, 4.0)]])
def test_a_month_with_no_row_or_a_null_value_is_a_gap_in_its_place(rows):
    result = monthly_result(rows)
    trend = tile_trend(answering(result)[0], NET, MAY_14)
    assert trend.status == "drawn" and trend.query is result
    assert [(point.month, point.value) for point in trend.points] == [(JAN, 1.0), (FEB, None), (MAR, 3.0), (APR, 4.0)]


# TC-104: whole numbers and exact decimals are values too
def test_a_count_and_an_exact_decimal_are_points():
    trend = tile_trend(answering(monthly_result([(JAN, 7), (FEB, Decimal("2.5")), (MAR, 0)]))[0], NET,
                       date(2026, 4, 16))
    assert trend.status == "drawn" and values(trend) == [7, Decimal("2.5"), 0]


# TC-105
def test_fewer_than_two_values_is_too_short_and_keeps_no_query():
    run, requests = answering(monthly_result([(FEB, 5.0)]))
    trend = tile_trend(run, NET, date(2026, 4, 16))
    assert len(requests) == 1
    assert (trend.status, trend.query, trend.message) == ("too_short", None, "")


# TC-105
@pytest.mark.parametrize("as_of", [date(2026, 2, 10), JANUARY_20])
def test_fewer_than_two_complete_months_is_too_short_without_a_query(as_of):
    run, requests = answering(monthly_result(FOUR_VALUES))
    trend = tile_trend(run, NET, as_of)
    assert requests == []
    assert (trend.status, trend.query, trend.points) == ("too_short", None, ())


# TC-106
def test_a_refusal_is_the_trends_reason_cut_to_300_characters_and_prints_nothing(capsys):
    trend = tile_trend(raising(QueryRejected("no " * 200)), NET, MAY_14)
    assert (trend.status, trend.message, trend.points, trend.query) == ("failed", "no " * 100, (), None)
    assert capsys.readouterr().err == ""


# TC-106
def test_any_other_error_gives_its_kind_and_one_line_on_the_error_stream(capsys):
    trend = tile_trend(raising(RuntimeError("boom")), NET, MAY_14)
    assert (trend.status, trend.message) == ("failed", "RuntimeError")
    assert capsys.readouterr().err == "dashboard: trend of tile 'Net revenue' failed: RuntimeError: boom\n"
    failed_query = QueryRejected("IOException: no file")
    failed_query.__cause__ = duckdb.IOException("no file")
    trend = tile_trend(raising(failed_query), NET, MAY_14)
    assert (trend.status, trend.message, trend.query) == ("failed", "IOException", None)
    assert capsys.readouterr().err == (
        "dashboard: trend of tile 'Net revenue' failed: QueryRejected: IOException: no file\n")


# TC-107
def test_a_drawn_trend_carries_the_first_warning():
    first = "No orders have arrived after 2026-04-30; the period to 2026-05-31 is incomplete."
    trend = tile_trend(answering(monthly_result(FOUR_VALUES, warnings=[first, "a second warning"]))[0], NET, MAY_14)
    assert (trend.status, trend.message) == ("drawn", first)


# TC-108
def test_a_trend_is_there_exactly_when_the_tile_has_a_number_and_changes_nothing(monkeypatch, curated, capsys):
    con = curated(MAY_14)
    tiles = [a_tile("net_revenue"), a_tile("completed_orders", "month_to_date"),
             a_tile("net_revenue", "quarter_to_date"), a_tile("gross_revenue", enabled=False),
             a_tile("refund_rate")]
    first = built(con, tiles, MAY_14).results
    by_title = {result.tile.title: result for result in first}
    assert [by_title[tile.title].status for tile in tiles] == ["ok", "refused", "incomplete", "ok", "ok"]
    for result in first:
        assert (result.trend is None) == (result.value is None), result.tile.title
    assert by_title["completed_orders month_to_date"].trend is None
    for title in ("net_revenue last_complete_month", "net_revenue quarter_to_date",
                  "gross_revenue last_complete_month"):
        assert by_title[title].trend.status == "drawn", title
    assert not by_title["gross_revenue last_complete_month"].tile.enabled
    assert capsys.readouterr().err == ""
    # N-1, R-008: with every trend failing, no tile differs in anything but its trend.
    failing_trends(monkeypatch, error=RuntimeError("the trend is down"))
    second = built(con, tiles, MAY_14).results
    assert [kept(result) for result in second] == [kept(result) for result in first]
    assert [result.trend.status for result in second if result.value is not None] == ["failed"] * 4
    assert [result.trend for result in second if result.value is None] == [None]
    assert len(capsys.readouterr().err.splitlines()) == 4


# TC-108: a tile that reads "No complete month yet" has no number and so no trend
def test_a_not_yet_tile_has_no_trend(january_lake):  # noqa: F811
    con = connect(january_lake)
    try:
        results = built(con, AUTOMATIC, JANUARY_20).results
    finally:
        con.close()
    assert [result.status for result in results] == ["not_yet"] * 11
    assert [result.trend for result in results] == [None] * 11


# TC-109
def test_the_trend_count_covers_failed_trends_of_shown_tiles_only():
    def result(title, trend, enabled=True):
        tile = Tile(key=title, title=title, metric="net_revenue", enabled=enabled)
        return TileResult(tile=tile, period=APRIL, status="ok", value=1.0, trend=trend)

    failed, short = Trend("failed", message="RuntimeError"), Trend("too_short")
    drawn = Trend("drawn", points=(TrendPoint(JAN, 1.0), TrendPoint(FEB, 2.0)))
    calm = [result("Drawn", drawn), result("Short", short), result("Off", failed, enabled=False),
            replace(result("No number", None), value=None, status="refused")]
    assert trend_failure_count(calm) == 0
    assert trend_failure_count([*calm, result("Failed", failed)]) == 1
    assert trend_failure_count([result("One", failed), *calm, result("Two", failed)]) == 2
    assert trend_failure_count([]) == 0


# TC-110
@pytest.mark.parametrize("as_of, every, start", [
    (MAY_14, "month", date(2026, 4, 1)), (APRIL_30, "month", date(2026, 4, 1)),
    (date(2026, 4, 29), "month", date(2026, 3, 1)), (date(2027, 1, 30), "month", date(2026, 12, 1)),
    (MAY_14, "quarter", date(2026, 1, 1)), (date(2026, 6, 30), "quarter", date(2026, 4, 1)),
    (date(2026, 6, 29), "quarter", date(2026, 1, 1)),
])
def test_the_start_of_the_last_complete_month_or_quarter(as_of, every, start):
    assert last_complete_start(as_of, every) == start


# TC-110
def test_the_short_month_label_comes_from_a_fixed_list():
    words = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert [short_month_label(date(2026, month, 1)) for month in range(1, 13)] == [f"{word} 2026" for word in words]
    assert short_month_label(date(2027, 2, 1)) == "Feb 2027"


# TC-111
def test_the_trend_module_holds_no_sql_and_imports_nothing_from_the_dashboard_module():
    source = (REPO / "harness" / "dashboard_trends.py").read_text(encoding="utf-8")
    for banned in ("select", "duckdb", "build_sql", "run_query"):
        assert banned not in source.lower(), banned
    assert len(source.splitlines()) <= 300
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            assert all(alias.name != "harness.dashboard" for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.module != "harness.dashboard"
            assert not (node.module == "harness" and any(alias.name == "dashboard" for alias in node.names))
    assert len((REPO / "harness" / "dashboard.py").read_text(encoding="utf-8").splitlines()) <= 300


# TC-SEC-14
def test_a_trend_request_holds_only_its_five_keys_and_runs_with_the_builds_own_values(monkeypatch, curated):
    con, limits = curated(MAY_14), Limits(max_rows_fetched=77)
    calls = recording_trends(monkeypatch)
    results = built(con, [*AUTOMATIC, EMEA], MAY_14, limits).results
    assert len(calls) == 12
    for result, (connection, request, metrics, as_of, used_limits) in zip(results, calls):
        assert set(request) <= {"metric", "from", "to", "every", "where"}
        assert request == trend_request(result.tile)
        assert connection is con and metrics is METRICS and as_of == MAY_14 and used_limits is limits
    assert [request["where"] for _, request, *_ in calls if "where" in request] == [{"region": "EMEA"}]


# TC-SEC-15
@pytest.mark.parametrize("result", [
    monthly_result([(JAN, 1.0), (FEB, float("nan")), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (FEB, float("inf")), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (FEB, Decimal("NaN")), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (FEB, True), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (FEB, "2.0"), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (FEB, [2.0]), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([*FOUR_VALUES, (date(2026, 5, 1), 5.0)]),
    monthly_result([(date(2025, 12, 1), 0.5), *FOUR_VALUES]),
    monthly_result([(JAN, 1.0), (date(2026, 2, 15), 2.0), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), ("2026-02-01", 2.0), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), (JAN, 1.5), (MAR, 3.0), (APR, 4.0)]),
    monthly_result([(JAN, 1.0), ([FEB], 2.0), (MAR, 3.0), (APR, 4.0)]),
    monthly_result(FOUR_VALUES, truncated=True),
    replace(monthly_result(FOUR_VALUES), columns=["period", "amount"]),
    replace(monthly_result(FOUR_VALUES), rows=[(JAN,), (FEB,)]),
    replace(monthly_result(FOUR_VALUES), rows=None),
    None,
])
def test_a_result_that_is_not_clean_points_is_a_failed_trend(result, capsys):
    trend = tile_trend(answering(result)[0], NET, MAY_14)
    assert (trend.status, trend.points, trend.query) == ("failed", (), None)
    assert trend.message.isidentifier()
    assert len(capsys.readouterr().err.splitlines()) == 1
    shown = TileResult(tile=NET, period=APRIL, status="ok", value=1.0, trend=trend)
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(shown,))
    assert render_page(dashboard, METRICS, "pydantic_agent")


# TC-SEC-15: an error inside any step stays inside tile_trend
@pytest.mark.parametrize("run, tile, as_of", [
    (answering(monthly_result(FOUR_VALUES))[0], NET, None),
    (answering(monthly_result(FOUR_VALUES))[0], NET, "2026-05-14"),
    (raising(KeyError("metric")), NET, MAY_14),
    (None, NET, MAY_14),
])
def test_an_error_in_any_step_is_a_failed_trend_never_an_error(run, tile, as_of, capsys):
    trend = tile_trend(run, tile, as_of)
    assert trend.status == "failed" and trend.message.isidentifier()
    assert len(capsys.readouterr().err.splitlines()) == 1


# TC-SEC-16
def test_an_error_that_names_a_path_reaches_the_error_stream_as_one_printable_line(capsys):
    failed_query = QueryRejected("IOException: cannot open /abs/path \x1b[2J")
    failed_query.__cause__ = duckdb.IOException("cannot open /abs/path \x1b[2J")
    for error, kind in ((failed_query, "IOException"), (OSError("/abs/path\nsecond line \x1b[2J"), "OSError")):
        trend = tile_trend(raising(error), NET, MAY_14)
        assert (trend.status, trend.message) == ("failed", kind)
        shown = TileResult(tile=NET, period=APRIL, status="ok", value=1.0, trend=trend)
        dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                              results=(shown,))
        html = render_page(dashboard, METRICS, "pydantic_agent")
        assert "/abs/path" not in html and "\x1b" not in html
        printed = capsys.readouterr().err
        assert printed.endswith("\n") and printed.count("\n") == 1
        line = printed[:-1]
        assert line.isprintable() and line.startswith("dashboard: trend of tile 'Net revenue' failed: ")
        assert "/abs/path" in line


# TC-SEC-16: one function prints the failure line for a tile and for a trend
def test_the_tile_and_the_trend_report_a_failure_through_one_function(monkeypatch, curated, capsys):
    shared = harness.dashboard_tiles.report_failure
    assert harness.dashboard.report_failure is shared and harness.dashboard_trends.report_failure is shared
    seen = []

    def spy(subject, tile, error):
        seen.append((subject, tile.metric, type(error).__name__))
        return shared(subject, tile, error)

    monkeypatch.setattr(harness.dashboard, "report_failure", spy)
    monkeypatch.setattr(harness.dashboard_trends, "report_failure", spy)
    real = harness.dashboard.run_metric

    def failing_tile(con, request, *others):
        if request["metric"] == "net_revenue":
            raise RuntimeError("the tile's query failed")
        return real(con, request, *others)

    monkeypatch.setattr(harness.dashboard, "run_metric", failing_tile)
    failing_trends(monkeypatch, {"units_sold": OSError("the trend's query failed")})
    results = built(curated(MAY_14), [a_tile("net_revenue"), a_tile("units_sold")], MAY_14).results
    assert seen == [("tile", "net_revenue", "RuntimeError"), ("trend of tile", "units_sold", "OSError")]
    assert [(result.tile.metric, result.status, result.trend and result.trend.status) for result in results] == [
        ("units_sold", "ok", "failed"), ("net_revenue", "failed", None)]
    assert capsys.readouterr().err.splitlines() == [
        "dashboard: tile 'net_revenue last_complete_month' failed: RuntimeError: the tile's query failed",
        "dashboard: trend of tile 'units_sold last_complete_month' failed: OSError: the trend's query failed"]


# E2E-101
def test_the_command_prints_only_the_path_when_every_trend_is_drawn(monkeypatch, project, capsys):
    for day in (MAY_14, APRIL_30):
        assert run_command(monkeypatch, "dashboard", "--as-of", day.isoformat()) == 0
        printed = capsys.readouterr()
        assert printed.out == f"{built_page(project, day)}\n" and printed.err == ""


# E2E-102
def test_failed_trends_are_counted_after_the_path_and_change_no_tile(monkeypatch, project, capsys):
    code, out, err, calm = run_dashboard(monkeypatch, capsys, project)
    path = str(built_page(project, MAY_14))
    assert (code, out, err) == (0, [path], []) and len(calm) == 11
    with monkeypatch.context() as patch:
        failing_trends(patch, {"net_revenue": RuntimeError("boom\nat /private/path")})
        code, out, err, tiles = run_dashboard(monkeypatch, capsys, project)
    assert (code, out) == (0, [path, "1 trend could not be drawn"])
    assert err == ["dashboard: trend of tile 'Net revenue' failed: RuntimeError: boom at /private/path"]
    assert tiles == calm
    with monkeypatch.context() as patch:
        failing_trends(patch, {"net_revenue": RuntimeError("boom"), "units_sold": KeyError("k")})
        code, out, err, tiles = run_dashboard(monkeypatch, capsys, project)
    assert (code, out) == (0, [path, "2 trends could not be drawn"])
    assert len(err) == 2 and all(line.isprintable() and "trend of tile" in line for line in err)
    assert {line.split("'")[1] for line in err} == {"Net revenue", "Units sold"}
    assert tiles == calm


# E2E-102: a tile problem is printed first
def test_the_tile_problem_line_comes_before_the_trend_line(monkeypatch, project, capsys):
    real = harness.dashboard.run_metric

    def failing_tile(con, request, *others):
        if request["metric"] == "all_orders":
            raise KeyError("k")
        return real(con, request, *others)

    monkeypatch.setattr(harness.dashboard, "run_metric", failing_tile)
    code, out, err, with_tile_problem = run_dashboard(monkeypatch, capsys, project)
    path = str(built_page(project, MAY_14))
    assert (code, out) == (0, [path, "1 tile has a problem"]) and len(err) == 1
    failing_trends(monkeypatch, {"net_revenue": RuntimeError("boom"), "units_sold": KeyError("k")})
    code, out, err, tiles = run_dashboard(monkeypatch, capsys, project)
    assert (code, out) == (0, [path, "1 tile has a problem", "2 trends could not be drawn"])
    assert len(err) == 3 and err[0].startswith("dashboard: tile 'All orders' failed: KeyError")
    assert all("trend of tile" in line for line in err[1:])
    assert tiles == with_tile_problem
    assert [tile["status"] for tile in tiles] == ["ok"] * 10 + ["failed"]


# Review CR-2: a finite value too large to draw or to print
@pytest.mark.parametrize("amounts", [
    [1e308, -1e308, 1.0, 2.0],
    [Decimal("1e26"), 1, 2, 3],
    [1.0, float(TOO_LARGE), 3.0, 4.0],
    [1.0, -TOO_LARGE, 3.0, 4.0],
    [1.0, Decimal(-TOO_LARGE), 3.0, 4.0],
])
def test_a_value_too_large_to_draw_is_a_failed_trend(amounts, capsys):
    trend = tile_trend(answering(monthly_result(list(zip(SAMPLE_MONTHS, amounts))))[0], NET, MAY_14)
    assert (trend.status, trend.message, trend.points, trend.query) == ("failed", "ValueError", (), None)
    assert len(capsys.readouterr().err.splitlines()) == 1
    shown = TileResult(tile=NET, period=APRIL, status="ok", value=1.0, trend=trend)
    assert trend_failure_count([shown]) == 1
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(shown,))
    assert render_page(dashboard, METRICS, "pydantic_agent")


# Review CR-2: through the command, the tile keeps its own number and the build goes on
@pytest.mark.parametrize("huge", [1e308, Decimal("1e26")])
def test_a_huge_point_is_counted_as_one_failed_trend_and_changes_no_tile(monkeypatch, project, capsys, huge):
    code, out, err, calm = run_dashboard(monkeypatch, capsys, project)
    path = str(built_page(project, MAY_14))
    assert (code, out, err) == (0, [path], []) and len(calm) == 11
    real = harness.metric_query.run_metric

    def with_a_huge_point(con, request, *others):
        answer = real(con, request, *others)
        if request["metric"] != "net_revenue":
            return answer
        at = answer.columns.index("value")
        first = [huge if index == at else cell for index, cell in enumerate(answer.rows[0])]
        return replace(answer, rows=[tuple(first), *answer.rows[1:]])

    monkeypatch.setattr(harness.metric_query, "run_metric", with_a_huge_point)
    code, out, err, tiles = run_dashboard(monkeypatch, capsys, project)
    assert (code, out) == (0, [path, "1 trend could not be drawn"])
    assert len(err) == 1 and err[0].startswith("dashboard: trend of tile 'Net revenue' failed: ValueError: ")
    assert tiles == calm


# Review CR-3: the trend keeps the request it sent
def test_a_drawn_trend_carries_the_very_request_that_ran():
    run, requests = answering(monthly_result(FOUR_VALUES))
    trend = tile_trend(run, EMEA, MAY_14)
    assert trend.status == "drawn" and len(requests) == 1 and trend.request is requests[0]
    assert trend.request == trend_request(EMEA)
    # Like the query, it is kept only for a drawn trend.
    assert tile_trend(answering(monthly_result([(FEB, 5.0)]))[0], NET, MAY_14).request is None
    assert tile_trend(answering(monthly_result(FOUR_VALUES))[0], NET, JANUARY_20).request is None
    assert tile_trend(raising(RuntimeError("boom")), NET, MAY_14).request is None
