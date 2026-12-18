"""Each tile's change, state and rank; one tile's failure never stops the rest (dashboard-tile T-002).

TC-023, TC-025 to TC-035, E2E-011, TC-SEC-08. Expected numbers come from a direct run_metric call
(tests.dashboard_support.direct); expected words are written out here from the spec and the design.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

import harness.dashboard
import harness.dashboard_periods
import harness.metric_query
from harness.config import Limits
from harness.dashboard import BuildContext, Dashboard, TileResult, build_dashboard, problem_count, rank_results
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile, load_tiles
from harness.metrics import load_metrics
from harness.sql_runner import QueryRejected, QueryResult, connect
from tests.dashboard_support import (APRIL_30, JANUARY_20, MAY_14, METRICS, PROFILE, PROJECT_METRICS, UNSET_KEY,
                                     built_page, dashboard_project, direct, direct_row, lake_root, read_page,
                                     run_command)
from tests.dashboard_support import january_lake  # noqa: F401  (a fixture, used by name)

APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
MONTHLY = {"from": "2026-04-01", "to": "2026-04-30", "every": "month", "compare": "previous"}
AUTOMATIC = load_tiles(Path("no-such-file"), METRICS)
RANK_WORDS = ["#1 · largest change"] + [f"#{number}" for number in range(2, 12)]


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


def built(con, tiles, as_of, metrics=METRICS) -> Dashboard:
    return build_dashboard(con, list(tiles), metrics, BuildContext(as_of, Limits(), f"as_of={as_of}.duckdb"))


def card(result: TileResult, metrics=METRICS) -> dict:
    """One hand-built or built result as the page shows it."""
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    (tile,) = read_page(render_page(dashboard, metrics, "pydantic_agent")).tiles
    return {part: text.strip() for part, text in tile.items() if isinstance(text, str)}


def made(title: str, status: str = "ok", percent=None, **more) -> TileResult:
    """A hand-built result for a tile titled `title`."""
    metric = more.pop("metric", "net_revenue")
    value = more.pop("value", 100.0 if status in ("ok", "incomplete") else None)
    change = more.pop("change", percent)
    return TileResult(tile=Tile(key=title, title=title, metric=metric), period=APRIL, status=status, value=value,
                      change=change, percent_change=percent, **more)


def formatted(value, unit: str) -> str:
    """R-005's formats, written out here from the spec."""
    if unit == "currency":
        return f"{float(value):,.2f}"
    if unit == "percent":
        return f"{float(value):.1f}%"
    return f"{int(value):,}"


def badge(row: dict, metric) -> str:
    """R-005 and A-2 written out: arrow, size (points for a rate), and the word from good_when."""
    arrow = "▲" if row["change"] > 0 else "▼"
    size = f"{abs(row['change']):.1f} points" if metric.unit == "percent" else f"{abs(row['percent_change']):.1f}%"
    word = "better" if (row["change"] > 0) == (metric.good_when == "up") else "worse"
    return f"{arrow} {size} · {word}"


def metric_of(title: str):
    return METRICS[title.strip().lower().replace(" ", "_")]


def recording(monkeypatch) -> list:
    """Every request the dashboard module sends to the metric layer, in order."""
    requests, real = [], harness.dashboard.run_metric

    def spy(con, request, *others):
        requests.append(request)
        return real(con, request, *others)

    monkeypatch.setattr(harness.dashboard, "run_metric", spy)
    return requests


def failing_for(monkeypatch, errors: dict) -> None:
    """Make the metric layer, as the dashboard module sees it, raise for the named metrics."""
    real = harness.dashboard.run_metric

    def stub(con, request, *others):
        if request["metric"] in errors:
            raise errors[request["metric"]]
        return real(con, request, *others)

    monkeypatch.setattr(harness.dashboard, "run_metric", stub)


def no_query(monkeypatch) -> None:
    def refuse(*arguments, **named):
        raise AssertionError("a query ran")

    monkeypatch.setattr(harness.dashboard, "run_metric", refuse)
    monkeypatch.setattr(harness.metric_query, "run_query", refuse)


# TC-023
@pytest.mark.parametrize("as_of, kind, days, before, status", [
    (MAY_14, "quarter_to_date", ("2026-04-01", "2026-05-14"), ("2026-01-01", "2026-02-14"), "incomplete"),
    # RA-2: 30 April ends its month, so the whole of April is compared with the whole of March.
    (APRIL_30, "month_to_date", ("2026-04-01", "2026-04-30"), ("2026-03-01", "2026-03-31"), "ok"),
])
@pytest.mark.parametrize("metric", ["completed_orders", "net_revenue", "refund_rate"])
def test_a_to_date_tile_is_two_requests_and_the_dashboard_works_out_the_change(monkeypatch, curated, as_of, kind,
                                                                               days, before, status, metric):
    con = curated(as_of)
    period_request = {"metric": metric, "from": days[0], "to": days[1]}
    before_request = {"metric": metric, "from": before[0], "to": before[1]}
    value = direct_row(con, period_request, as_of)["value"]
    previous = direct_row(con, before_request, as_of)["value"]
    requests = recording(monkeypatch)
    (result,) = built(con, [a_tile(metric, kind)], as_of).results
    assert result.status == status and result.value == value
    assert result.change == value - previous
    assert result.percent_change == pytest.approx(100 * (value - previous) / previous)
    assert requests == [period_request, before_request]
    assert [query.sql for query in result.queries] == [direct(con, period_request, as_of).sql,
                                                       direct(con, before_request, as_of).sql]
    assert (result.rank is not None) == (status == "ok")
    shown = card(result)
    assert shown["value"] == formatted(value, METRICS[metric].unit)
    assert shown["versus"] == f"vs {result.period.previous_label}" and "to" in result.period.previous_label


@pytest.fixture
def pages(project, monkeypatch):
    """The pages the command builds as of both dates, read back: {as-of date: Page}."""
    read = {}
    for day in (MAY_14, APRIL_30):
        assert run_command(monkeypatch, "dashboard", "--as-of", day.isoformat()) == 0
        read[day] = read_page(built_page(project, day).read_text(encoding="utf-8"))
    return read


# TC-025
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_each_ranked_tile_shows_its_change_with_an_arrow_and_better_or_worse(pages, curated, as_of):
    tiles = pages[as_of].tiles
    assert len(tiles) == 11
    for tile in tiles:
        metric = metric_of(tile["title"])
        row = direct_row(curated(as_of), {"metric": metric.name, **MONTHLY}, as_of)
        assert tile["change"].strip() == badge(row, metric)
        assert ("points" in tile["change"]) == (metric.unit == "percent")
        assert ("%" in tile["change"]) == (metric.unit != "percent")
        assert tile["versus"].strip() == "vs March 2026"
        assert "note" not in tile


# TC-025: the plan's own figure
def test_the_refund_rate_changes_in_points(pages):
    (tile,) = [tile for tile in pages[MAY_14].tiles if tile["title"].strip() == "Refund rate"]
    assert tile["change"].strip() == "▼ 2.1 points · better"


# TC-025: R-005's examples, on figures written by hand
@pytest.mark.parametrize("metric, change, percent, words", [
    ("refund_amount", 310.0, 8.9, "▲ 8.9% · worse"),
    ("refund_amount", -310.0, -8.94, "▼ 8.9% · better"),
    ("refund_rate", 0.8, 12.3, "▲ 0.8 points · worse"),
    ("refund_rate", -0.84, -12.3, "▼ 0.8 points · better"),
    ("net_revenue", 5000.0, 14.71, "▲ 14.7% · better"),
    ("completed_orders", -12, -8.6, "▼ 8.6% · worse"),
])
def test_the_badge_reads_better_or_worse_by_good_when(metric, change, percent, words):
    shown = card(made("Hand built", metric=metric, change=change, percent=percent))
    assert shown["change"] == words and shown["versus"] == "vs March 2026"


# TC-025, PA-5
@pytest.mark.parametrize("metric, zero", [("net_revenue", 0.0), ("completed_orders", 0), ("refund_rate", 0.0)])
def test_a_change_of_exactly_zero_reads_no_change(metric, zero):
    shown = card(made("Flat", metric=metric, change=zero, percent=0.0))
    assert shown["change"] == "no change" and shown["versus"] == "vs March 2026"


# RA-1 (review CR-1): a change the badge would show as 0.0 is "no change" too, and such a tile is not ranked
@pytest.mark.parametrize("metric, change, percent", [
    ("refund_rate", 0.04, 50.0), ("refund_rate", -0.04, -400.0), ("net_revenue", 0.5, 1e-7),
    ("net_revenue", -3.0, -0.04), ("completed_orders", 1, 0.049),
])
def test_a_change_that_would_display_as_zero_reads_no_change_and_is_not_ranked(metric, change, percent):
    result = made("Nearly flat", metric=metric, change=change, percent=percent)
    shown = card(result)
    assert shown["change"] == "no change" and shown["versus"] == "vs March 2026"
    (placed,) = rank_results([result], METRICS)
    assert placed.rank is None
    # Switched off, it waits for no rank either: the page and the order use the one rule.
    hidden = replace(result, tile=replace(result.tile, enabled=False))
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="x.duckdb", results=(hidden,))
    assert 'class="rank"' not in render_page(dashboard, METRICS, "pydantic_agent")


# RA-1: the smallest change the badge shows as 0.1 still has its arrow and its rank
@pytest.mark.parametrize("metric, change, percent, words", [
    ("refund_rate", 0.06, 0.01, "▲ 0.1 points · worse"),
    ("net_revenue", -3.0, -0.06, "▼ 0.1% · worse"),
])
def test_a_change_that_displays_as_a_tenth_keeps_its_arrow_and_its_rank(metric, change, percent, words):
    result = made("Just moved", metric=metric, change=change, percent=percent)
    assert card(result)["change"] == words
    assert rank_results([result], METRICS)[0].rank == 1


# RA-3 (review CR-3): a rate that was zero before has a change in points, and no percent to be ranked by
@pytest.mark.parametrize("change, words", [(2.0, "▲ 2.0 points · worse"), (-1.5, "▼ 1.5 points · better")])
def test_a_rate_whose_previous_value_was_zero_shows_its_change_in_points_unranked(change, words):
    result = made("From zero", metric="refund_rate", change=change, percent=None)
    shown = card(result)
    assert shown["change"] == words and shown["versus"] == "vs March 2026"
    assert rank_results([result], METRICS)[0].rank is None


def answering(monkeypatch, values: list) -> None:
    """Make the metric layer, as the dashboard module sees it, answer the next requests with these values."""
    waiting = list(values)

    def stub(con, request, *others):
        return QueryResult("the query", ["value"], [(waiting.pop(0),)], False, 0.0)

    monkeypatch.setattr(harness.dashboard, "run_metric", stub)


# RA-3, through the build: a to-date rate from 0% to 2%
def test_a_to_date_rate_from_zero_is_built_with_its_points_and_no_rank(monkeypatch, curated):
    answering(monkeypatch, [2.0, 0.0])
    (result,) = built(curated(APRIL_30), [a_tile("refund_rate", "month_to_date")], APRIL_30).results
    assert (result.status, result.value, result.change, result.percent_change) == ("ok", 2.0, 2.0, None)
    assert result.rank is None
    shown = card(result)
    assert shown["change"] == "▲ 2.0 points · worse" and shown["versus"] == "vs 1 to 31 March 2026"
    # A metric that is not a rate keeps BA-6's words.
    answering(monkeypatch, [2.0, 0.0])
    (other,) = built(curated(APRIL_30), [a_tile("net_revenue", "month_to_date")], APRIL_30).results
    assert card(other)["change"] == "no comparison · 1 to 31 March 2026 was zero" and other.rank is None


# Review S-1: exact decimals from the data are worked with like any other number
@pytest.mark.parametrize("metric, words, value", [("net_revenue", "▲ 175.0% · better", "5.50"),
                                                   ("refund_rate", "▲ 3.5 points · worse", "5.5%")])
def test_a_to_date_tile_works_with_exact_decimal_values(monkeypatch, curated, capsys, metric, words, value):
    answering(monkeypatch, [Decimal("5.5"), Decimal("2")])
    (result,) = built(curated(APRIL_30), [a_tile(metric, "month_to_date")], APRIL_30).results
    assert capsys.readouterr().err == ""
    assert (result.status, result.change, result.percent_change, result.rank) == ("ok", Decimal("3.5"), 175, 1)
    shown = card(result)
    assert shown["change"] == words and shown["value"] == value


# TC-025: a metric that does not say which direction is good
def test_a_metric_without_good_when_shows_no_word(tmp_path):
    text = PROJECT_METRICS.read_text()
    assert text.count('unit = "currency"\ngood_when = "up"\n') == 3
    (tmp_path / "metrics.toml").write_text(text.replace('unit = "currency"\ngood_when = "up"\n',
                                                        'unit = "currency"\n', 1))
    metrics = load_metrics(tmp_path / "metrics.toml")
    assert metrics["net_revenue"].good_when == "" and metrics["gross_revenue"].good_when == "up"
    assert card(made("Plain", change=5000.0, percent=14.7), metrics)["change"] == "▲ 14.7%"
    assert card(made("Plain", change=-5000.0, percent=-14.7), metrics)["change"] == "▼ 14.7%"
    assert card(made("Judged", metric="gross_revenue", change=1.0, percent=1.0), metrics)["change"] == "▲ 1.0% · better"


# TC-026
@pytest.mark.parametrize("tile, request_, reason", [
    (a_tile("net_revenue", "last_complete_quarter"),
     {"from": "2026-01-01", "to": "2026-03-31", "every": "quarter", "compare": "previous"},
     "no data for October to December 2025"),
    (a_tile("net_revenue", start="2026-03-01", end="2026-03-15"), {"from": "2026-03-01", "to": "2026-03-15"},
     "the dates are not one whole month or quarter"),
])
def test_a_tile_with_nothing_to_compare_with_says_so_and_is_not_ranked(monkeypatch, curated, tile, request_, reason):
    con = curated(MAY_14)
    requests = recording(monkeypatch)
    (result,) = built(con, [tile], MAY_14).results
    assert requests == [{"metric": "net_revenue", **request_}]
    assert result.status == "ok" and result.percent_change is None and result.rank is None
    assert result.value == direct_row(con, requests[0], MAY_14)["value"]
    shown = card(result)
    assert shown["value"] == formatted(result.value, "currency")
    assert shown["change"] == f"no comparison · {reason}"
    assert not {"versus", "rank", "note"} & set(shown)
    for sign in ("%", "points", "▲", "▼", "better", "worse"):
        assert sign not in shown["change"]


# TC-026, D-3: a previous value of zero gives a change and no percent, so nothing to rank by
def test_a_previous_value_of_zero_reads_no_comparison():
    shown = card(made("From nothing", change=5.0, percent=None))
    assert shown["change"] == "no comparison · March 2026 was zero" and "versus" not in shown


# TC-027
def test_ranked_tiles_come_first_by_size_of_percent_change_and_the_rest_keep_their_order():
    configured = [
        made("A", percent=-8.6), made("B", percent=14.7), made("C", percent=2.9), made("D", percent=-2.9),
        made("E", percent=2.9), made("Zero", percent=0.0),
        made("Incomplete", "incomplete", percent=-31.5, message="not all of it has arrived"),
        made("Nothing before"), made("Refused", "refused", message="No orders have arrived."),
        made("Empty", "no_rows"), made("Failed", "failed", message="IOException"),
        made("Not yet", "not_yet", message="No complete month yet"),
        made("Rate", metric="refund_rate", change=0.1, percent=50.0),
    ]
    ranked = rank_results(configured, METRICS)
    # RA-1: "Zero" reads "no change", so it is not ranked; it keeps its configured place among the unranked.
    assert [result.tile.title for result in ranked] == [
        "Rate", "B", "A", "C", "D", "E", "Zero",
        "Incomplete", "Nothing before", "Refused", "Empty", "Failed", "Not yet"]
    assert [result.rank for result in ranked] == [1, 2, 3, 4, 5, 6, None, None, None, None, None, None, None]
    assert list(ranked[6:]) == configured[5:12]
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="x.duckdb", results=ranked)
    tiles = read_page(render_page(dashboard, METRICS, "pydantic_agent")).tiles
    assert [tile["id"] for tile in tiles] == [f"t{number}" for number in range(1, 14)]
    assert [tile["title"].strip() for tile in tiles[:3]] == ["Rate", "B", "A"]
    assert [tile.get("rank", "").strip() for tile in tiles] == RANK_WORDS[:6] + [""] * 7
    assert tiles[0]["change"].strip() == "▲ 0.1 points · worse"


# TC-027: R-006's own example
def test_the_spec_example_order():
    ranked = rank_results([made("A", percent=-8.6), made("B", percent=14.7), made("C", percent=2.9),
                           made("Late", "incomplete", percent=-31.5)], METRICS)
    assert [(result.tile.title, result.rank) for result in ranked] == [("B", 1), ("A", 2), ("C", 3), ("Late", None)]


# TC-028
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_the_page_puts_the_largest_change_first(pages, curated, as_of):
    sizes = {name: abs(direct_row(curated(as_of), {"metric": name, **MONTHLY}, as_of)["percent_change"])
             for name in METRICS}
    expected = sorted(METRICS, key=lambda name: -sizes[name])
    tiles = pages[as_of].tiles
    assert [metric_of(tile["title"]).name for tile in tiles] == expected
    assert [tile["rank"].strip() for tile in tiles] == RANK_WORDS
    assert [tile["id"] for tile in tiles] == [f"t{number}" for number in range(1, 12)]
    assert expected != list(METRICS)


# TC-029
def test_a_period_past_the_last_arrival_day_is_incomplete_and_unranked(curated):
    con = curated(MAY_14)
    request = {"metric": "active_customers", "from": "2026-04-01", "to": "2026-05-14"}
    (warning,) = direct(con, request, MAY_14).warnings
    assert warning == "No orders have arrived after 2026-04-30; the period to 2026-05-14 is incomplete."
    (result,) = built(con, [a_tile("active_customers", "quarter_to_date")], MAY_14).results
    assert (result.status, result.message, result.rank) == ("incomplete", warning, None)
    assert result.value == direct_row(con, request, MAY_14)["value"] and result.percent_change is not None
    shown = card(result)
    assert shown["value"] == formatted(result.value, "count")
    assert shown["change"].startswith(("▲", "▼")) and shown["versus"] == "vs 1 January to 14 February 2026"
    assert shown["note"].startswith("Incomplete period") and warning in shown["note"]
    assert "rank" not in shown and shown["status"] == "incomplete"
    assert shown["period"] == "1 April to 14 May 2026 (quarter to date)"


# TC-030
def test_a_request_the_metric_layer_refuses_is_the_tiles_own_state(curated):
    con = curated(MAY_14)
    with pytest.raises(QueryRejected) as refusal:
        direct(con, {"metric": "completed_orders", "from": "2026-05-01", "to": "2026-05-14"}, MAY_14)
    sentence = str(refusal.value)
    assert sentence == "No orders have arrived after 2026-04-30; the request starts on 2026-05-01."
    assert refusal.value.__cause__ is None
    tiles = [a_tile("net_revenue"), a_tile("completed_orders", "month_to_date"), a_tile("gross_revenue")]
    results = built(con, tiles, MAY_14).results
    (result,) = [result for result in results if result.tile.period == "month_to_date"]
    assert (result.status, result.message, result.value, result.queries) == ("refused", sentence, None, ())
    assert [other.status for other in results if other is not result] == ["ok", "ok"] and results[-1] is result
    shown = card(result)
    assert shown["note"].startswith("No data for this period") and shown["note"].endswith(sentence)
    assert not {"value", "change", "versus", "rank"} & set(shown) and shown["status"] == "refused"


# TC-030: a long refusal is cut before it reaches the page
def test_a_refusal_shown_on_a_tile_is_at_most_300_characters(monkeypatch, curated):
    failing_for(monkeypatch, {"net_revenue": QueryRejected("no " * 200)})
    (result,) = built(curated(MAY_14), [a_tile("net_revenue")], MAY_14).results
    assert result.status == "refused" and result.message == ("no " * 100)


# TC-031
@pytest.mark.parametrize("rows", [[], [(date(2026, 4, 1), None, None, None, None)]])
def test_no_row_or_a_null_value_is_its_own_state_and_never_shows_zero(monkeypatch, curated, rows):
    columns = ["period", "value", "previous_value", "change", "percent_change"]
    monkeypatch.setattr(harness.dashboard, "run_metric",
                        lambda *arguments: QueryResult("the query", columns, rows, False, 0.0))
    (result,) = built(curated(MAY_14), [a_tile("completed_orders")], MAY_14).results
    assert (result.status, result.value, result.rank) == ("no_rows", None, None)
    shown = card(result)
    assert shown["note"] == "No rows for this period" and shown["status"] == "no_rows"
    assert not {"value", "change", "versus", "rank"} & set(shown)


def database_failure(monkeypatch, cause: Exception, where: str) -> str:
    """Make the query for units sold fail as sql_runner.run_query reports a database error; returns its text."""
    message = f"{type(cause).__name__}: cannot open {where}/as_of=x.duckdb\nsecond line \x1b[31m‮ of detail"
    real = harness.metric_query.run_query

    def stub(con, sql, limits, params=None):
        if "f.quantity" in sql:
            raise QueryRejected(message) from cause
        return real(con, sql, limits, params)

    monkeypatch.setattr(harness.metric_query, "run_query", stub)
    return message


# TC-032
@pytest.mark.parametrize("cause", [duckdb.IOException("disk"), duckdb.InterruptException("stopped")])
def test_a_failed_query_is_that_tiles_state_and_its_detail_goes_to_the_error_stream(monkeypatch, project, capsys,
                                                                                   curated_lake, cause):
    database_failure(monkeypatch, cause, str(lake_root(curated_lake)))
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(built_page(project, MAY_14)), "1 tile has a problem"]
    html = built_page(project, MAY_14).read_text(encoding="utf-8")
    tiles = read_page(html).tiles
    (failed,) = [tile for tile in tiles if tile["status"] == "failed"]
    assert failed["title"].strip() == "Units sold" and tiles[-1] is failed
    assert " ".join(failed["note"].split()) == f"The query failed {type(cause).__name__}"
    assert not {"value", "change", "rank"} & set(failed)
    others = [tile for tile in tiles if tile is not failed]
    assert len(others) == 10 and all(tile["status"] == "ok" and tile["value"].strip() for tile in others)
    assert [tile["rank"].strip() for tile in others] == RANK_WORDS[:10]
    # PA-7: the detail is on the error stream, as one printable line, and nowhere in the page.
    assert printed.err.count("\n") == 1 and printed.err.endswith("\n")
    line = printed.err.rstrip("\n")
    assert line.isprintable() and "Units sold" in line
    assert f"cannot open {lake_root(curated_lake)}/as_of=x.duckdb" in line and "of detail" in line
    for part in ("cannot open", "as_of=x.duckdb", "second line", "of detail", str(lake_root(curated_lake))):
        assert part not in html


# TC-SEC-08
def test_no_path_reaches_the_page_when_a_query_fails(monkeypatch, project, capsys, curated_lake):
    places = (str(project), str(lake_root(curated_lake)), str(Path.home()))
    database_failure(monkeypatch, duckdb.IOException("disk"), " and ".join(places))
    config_file = project / "harness.toml"
    assert run_command(monkeypatch, "--config", config_file, "dashboard", "--as-of", "2026-05-14") == 0
    detail = capsys.readouterr().err
    assert all(place in detail for place in places)
    html = built_page(project, MAY_14).read_text(encoding="utf-8")
    page = read_page(html)
    assert [tile["status"] for tile in page.tiles].count("failed") == 1
    for place in places:
        assert place not in html
    assert "--config" not in html and "harness.toml" not in html
    assert "python -m pydantic_agent dashboard --as-of 2026-05-14" in page.texts["built"]


# TC-033: through build_dashboard, where a to-date tile can be given
def test_any_error_in_one_tile_is_that_tiles_state(monkeypatch, curated):
    con = curated(APRIL_30)
    tiles = [a_tile("net_revenue"), a_tile("gross_revenue"), a_tile("completed_orders", "month_to_date"),
             a_tile("refund_rate"), a_tile("all_orders")]
    real, seen = harness.dashboard.run_metric, []

    def stub(con, request, *others):
        seen.append(request)
        if request["metric"] == "net_revenue":
            raise RuntimeError("boom at /private/path")
        if request["metric"] == "gross_revenue":
            raise KeyError("missing")
        if request["metric"] == "completed_orders" and request["from"] == "2026-03-01":
            raise QueryRejected("IOException: no file") from duckdb.IOException("no file")
        return real(con, request, *others)

    monkeypatch.setattr(harness.dashboard, "run_metric", stub)
    results = built(con, tiles, APRIL_30).results
    by_title = {result.tile.title: result for result in results}
    assert [(by_title[tile.title].status, by_title[tile.title].message) for tile in tiles[:3]] == [
        ("failed", "RuntimeError"), ("failed", "KeyError"), ("failed", "IOException")]
    assert [request["from"] for request in seen if request["metric"] == "completed_orders"] == [
        "2026-04-01", "2026-03-01"]
    for title in ("refund_rate last_complete_month", "all_orders last_complete_month"):
        assert by_title[title].status == "ok" and by_title[title].rank in (1, 2)
    assert [result.tile.title for result in results[2:]] == [tile.title for tile in tiles[:3]]
    for result in results[2:]:
        assert (result.value, result.rank) == (None, None)
        shown = card(result)
        assert shown["note"] == f"The query failed {result.message}" and "boom" not in str(shown)
    assert problem_count(results) == 3


# TC-033, TC-034: through the command
def test_two_failing_tiles_leave_the_page_written_and_are_counted(monkeypatch, project, capsys):
    failing_for(monkeypatch, {"net_revenue": RuntimeError("boom\nat /private/path"), "units_sold": KeyError("k")})
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(built_page(project, MAY_14)), "2 tiles have a problem"]
    lines = printed.err.splitlines()
    assert len(lines) == 2 and "Net revenue" in lines[0] and "RuntimeError: boom at /private/path" in lines[0]
    assert "Units sold" in lines[1] and "KeyError" in lines[1]
    html = built_page(project, MAY_14).read_text(encoding="utf-8")
    tiles = read_page(html).tiles
    assert [tile["status"] for tile in tiles] == ["ok"] * 9 + ["failed"] * 2
    assert [tile["title"].strip() for tile in tiles[9:]] == ["Net revenue", "Units sold"]
    assert "boom" not in html and "/private/path" not in html


# TC-034
def test_the_problem_count_leaves_out_incomplete_and_not_yet_tiles():
    calm = [made("A", percent=1.0), made("Late", "incomplete", percent=2.0), made("Early", "not_yet"),
            made("Nothing before")]
    assert problem_count(calm) == 0
    assert problem_count([*calm, made("Refused", "refused")]) == 1
    assert problem_count([*calm, made("Empty", "no_rows"), made("Failed", "failed")]) == 2
    assert problem_count([made("Refused", "refused"), made("Empty", "no_rows"), made("Failed", "failed")]) == 3


# BA-8 (the user, 2026-12-18): the count covers only tiles that are shown.
def test_the_problem_count_leaves_out_switched_off_tiles():
    refused = made("Refused", "refused")
    switched_off = TileResult(tile=Tile(key="Off", title="Off", metric="net_revenue", enabled=False), period=APRIL,
                              status="failed", value=None, change=None, percent_change=None)
    assert problem_count([refused, switched_off]) == 1


# TC-034: one refused tile, through the command
def test_one_refused_tile_prints_one_tile_has_a_problem(monkeypatch, project, capsys):
    failing_for(monkeypatch, {"all_orders": QueryRejected("No orders have arrived.")})
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(built_page(project, MAY_14)), "1 tile has a problem"]
    # A refusal is the metric layer's own sentence, shown on the tile; nothing about it goes to the error stream.
    assert printed.err == ""
    (refused,) = [tile for tile in read_page(built_page(project, MAY_14).read_text(encoding="utf-8")).tiles
                  if tile["status"] == "refused"]
    assert " ".join(refused["note"].split()) == "No data for this period No orders have arrived."


# TC-035
@pytest.mark.parametrize("as_of, kind, words", [
    (JANUARY_20, "last_complete_month", "No complete month yet"),
    (date(2026, 1, 30), "last_complete_month", "No complete month yet"),
    (date(2026, 3, 15), "last_complete_quarter", "No complete quarter yet"),
])
def test_with_no_complete_period_yet_the_tile_says_so_and_runs_no_query(monkeypatch, curated, as_of, kind, words):
    no_query(monkeypatch)
    results = built(curated(MAY_14), [a_tile("net_revenue", kind), a_tile("refund_rate", kind)], as_of).results
    for result in results:
        assert (result.status, result.message) == ("not_yet", words)
        assert (result.value, result.change, result.rank, result.queries) == (None, None, None, ())
        shown = card(result)
        assert shown["note"] == words and shown["status"] == "not_yet"
        assert not {"value", "change", "versus", "rank"} & set(shown)
        assert shown["period"] == kind.replace("_", " ")
    assert problem_count(results) == 0


# Review CR-9: "not yet" follows the tile's period, not the words the page shows for it
def test_no_complete_month_yet_does_not_depend_on_the_periods_display_words(monkeypatch, curated):
    no_query(monkeypatch)
    monkeypatch.setattr(harness.dashboard_periods, "LAST_COMPLETE_MONTH", "the month before")
    (result,) = built(curated(MAY_14), [a_tile("net_revenue")], JANUARY_20).results
    assert (result.status, result.message) == ("not_yet", "No complete month yet")
    assert card(result)["period"] == "the month before"


# TC-035
def test_the_first_complete_month_is_built(curated):
    con, as_of = curated(MAY_14), date(2026, 2, 1)
    (result,) = built(con, [a_tile("net_revenue")], as_of).results
    january = {"metric": "net_revenue", "from": "2026-01-01", "to": "2026-01-31", "every": "month",
               "compare": "previous"}
    assert result.status == "ok" and result.value == direct_row(con, january, as_of)["value"]
    assert result.value is not None and result.percent_change is None
    assert card(result)["change"] == "no comparison · no data for December 2025"


# E2E-011
def test_a_page_as_of_20_january_has_no_complete_month_yet(monkeypatch, tmp_path, curated_lake, january_lake, capsys):
    project = (tmp_path / "project").resolve()
    dashboard_project(project, curated_lake)
    (project / "harness.toml").write_text(f'{PROFILE}[lake]\nroot = "{january_lake.parent.parent}"\n')
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(project)
    (project / "dashboard.toml").write_text(
        '[[tile]]\nmetric = "completed_orders"\ntitle = "Completed orders, month to date"\n'
        'period = "month_to_date"\n\n'
        '[[tile]]\nmetric = "average_order_value"\ntitle = "Average order value, by quarter"\n'
        'period = "last_complete_quarter"\n', encoding="utf-8")
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-01-20") == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(built_page(project, JANUARY_20))] and printed.err == ""
    tiles = read_page(built_page(project, JANUARY_20).read_text(encoding="utf-8")).tiles
    assert len(tiles) == 13
    automatic = [tile for tile in tiles if "," not in tile["title"]]
    assert [tile["title"].strip() for tile in automatic] == [tile.title for tile in AUTOMATIC]
    for tile in automatic:
        assert tile["status"] == "not_yet" and tile["note"].strip() == "No complete month yet"
        assert not {"value", "change", "rank"} & set(tile)
    by_title = {tile["title"].strip(): tile for tile in tiles}
    quarter = by_title["Average order value, by quarter"]
    assert quarter["status"] == "not_yet" and quarter["note"].strip() == "No complete quarter yet"
    to_date = by_title["Completed orders, month to date"]
    con = connect(january_lake)
    try:
        value = direct_row(con, {"metric": "completed_orders", "from": "2026-01-01", "to": "2026-01-20"},
                           JANUARY_20)["value"]
    finally:
        con.close()
    assert to_date["status"] == "ok" and to_date["value"].strip() == formatted(value, "count")
    assert to_date["change"].strip() == "no comparison · no data for 1 to 20 December 2025"
    assert "rank" not in to_date and to_date["period"].strip() == "1 to 20 January 2026 (month to date)"
