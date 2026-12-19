"""The Query pop-up shows the query that ran; the page carries its one style and one script (dashboard-tile T-004).

TC-060 to TC-067. The expected SQL, parameters and rows come from a direct run_metric call
(tests.dashboard_support.direct), never from dashboard code; expected words are written out here from the
spec (R-009) and the design (D-12, D-14, D-24).
"""

import json
from dataclasses import fields
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from harness.config import Limits
from harness.dashboard import BuildContext, Dashboard, TileResult, build_dashboard
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile, load_tiles
from harness.sql_runner import QueryResult, connect, run_query
from tests.dashboard_support import (APRIL_30, MAY_14, METRICS, REPO, UNSET_KEY, built_page, dashboard_project,
                                     direct, read_dialogs, read_page, run_command)

APRIL = Period(date(2026, 4, 1), date(2026, 4, 30), "last complete month", "April 2026", "month",
               date(2026, 3, 1), date(2026, 3, 31), "March 2026")
MONTHLY = {"from": "2026-04-01", "to": "2026-04-30", "every": "month", "compare": "previous"}
STYLES_FILE = REPO / "harness" / "dashboard_page.css"
SCRIPT_FILE = REPO / "harness" / "dashboard_page.js"
# chart-output E-2 (D-11, SA-1): the second script file, joined after the first in the page's one script block.
CHART_SCRIPT_FILE = REPO / "harness" / "dashboard_charts.js"
# monitor E-3 (D-21, SA-2): the third script file, joined after the chart script in the same block.
MOVED_SCRIPT_FILE = REPO / "harness" / "dashboard_moved.js"
# BA-10: the pop-up says its rows are rounded; the tile's number and the copied query are not.
ROUNDED = "Values are rounded to 2 decimal places for display."
SAMPLE = ('[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA (see https://example.test)"\n'
          'where = { region = "EMEA" }\n'
          '[[tile]]\nmetric = "completed_orders"\ntitle = "Orders, quarter to date"\nperiod = "quarter_to_date"\n'
          '[[tile]]\nmetric = "completed_orders"\ntitle = "Orders, month to date"\nperiod = "month_to_date"\n'
          '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n')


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
def full_page(tmp_path, curated_lake, monkeypatch) -> str:
    """The page the command builds as of 2026-05-14 from SAMPLE: extras, a to-date pair and a switched-off tile."""
    project = (tmp_path / "project").resolve()
    dashboard_project(project, curated_lake, tiles_text=SAMPLE)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(project)
    assert run_command(monkeypatch, "dashboard", "--as-of", MAY_14.isoformat()) == 0
    return built_page(project, MAY_14).read_text(encoding="utf-8")


def built(con, tiles, as_of) -> Dashboard:
    return build_dashboard(con, list(tiles), METRICS, BuildContext(as_of, Limits(), f"as_of={as_of}.duckdb"))


def rendered(dashboard: Dashboard) -> str:
    return render_page(dashboard, METRICS, "pydantic_agent")


def dialog_of(result: TileResult) -> dict:
    """The pop-up of one hand-built or built result."""
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(result,))
    (dialog,) = read_dialogs(rendered(dashboard)).values()
    return dialog


def made(status: str = "ok", **more) -> TileResult:
    return TileResult(tile=Tile(key="Hand built", title="Hand built", metric="net_revenue"), period=APRIL,
                      status=status, **more)


def shown_params(text: str) -> list:
    """The parameters as the pop-up words them: "Parameters: " and a JSON list."""
    assert text.startswith("Parameters: ")
    return json.loads(text.removeprefix("Parameters: "))


def as_shown(params: list) -> list:
    """A date is shown as its ISO text; every other parameter as it is."""
    return [value.isoformat() if isinstance(value, date) else value for value in params]


def shown(value) -> str:
    """A row value as the pop-up words it (BA-10): a decimal value rounded to at most 2 places, anything else as it is."""
    if type(value) is float:
        # Adding zero turns a rounded "-0.0" into "0.0".
        return str(round(value, 2) + 0.0)
    if type(value) is Decimal:
        return str(value if value.as_tuple().exponent >= -2 else value.quantize(Decimal("0.01")))
    return str(value)


def cells(row) -> list:
    return [shown(value) for value in row]


# TC-060
def test_run_query_records_a_copy_of_its_parameters(curated, limits):
    params = [3, "x"]
    result = run_query(curated(MAY_14), "SELECT ? AS a, ? AS b", limits, params)
    assert result.rows == [(3, "x")] and result.params == [3, "x"] and result.params is not params
    params.append("changed afterwards")
    assert result.params == [3, "x"]
    assert run_query(curated(MAY_14), "SELECT 1 AS a", limits).params == []


# TC-060, SA-9
def test_params_is_the_last_field_and_the_five_value_constructor_still_works():
    result = QueryResult("x", [], [], False, 0.0)
    assert result.params == [] and result.warnings == []
    assert [field.name for field in fields(QueryResult)] == ["sql", "columns", "rows", "truncated", "seconds",
                                                             "warnings", "params"]
    assert QueryResult("x", [], [], False, 0.0).params is not result.params


# TC-061
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_each_tiles_dialog_shows_the_query_that_ran(curated, as_of):
    con = curated(as_of)
    dashboard = built(con, load_tiles(Path("no-such-file"), METRICS), as_of)
    dialogs = read_dialogs(rendered(dashboard))
    assert list(dialogs) == [f"t{number}-query" for number in range(1, 12)]
    for result, dialog in zip(dashboard.results, dialogs.values()):
        expected = direct(con, {"metric": result.tile.metric, **MONTHLY}, as_of)
        assert expected.params, "the metric layer binds the period's dates"
        assert dialog["heading"] == f"{result.tile.title} · as of {as_of.isoformat()}"
        assert dialog["sql"] == [result.queries[0].sql] == [expected.sql]
        assert [shown_params(text) for text in dialog["params"]] == [as_shown(expected.params)]
        assert result.queries[0].params == expected.params
        # D-24: the curated file's name only.
        assert dialog["source"] == [f"as_of={as_of.isoformat()}.duckdb"]
        (table,) = dialog["tables"]
        assert table["columns"] == expected.columns and table["rows"] == [cells(row) for row in expected.rows]
        assert shown(result.value) in table["rows"][0]
        assert ROUNDED in dialog["text"]
        (request,) = [json.loads(text) for text in dialog["request"]]
        assert (request["metric"], request["from"], request["to"]) == (result.tile.metric, "2026-04-01", "2026-04-30")
        assert dialog["copy"] == [{"class": "copy", "type": "button"}] and not dialog["none"]


# TC-061: the name of the curated file the command opened, and nothing of its folder
def test_the_built_page_names_the_curated_file_only(full_page, curated_lake):
    sources = [source for dialog in read_dialogs(full_page).values() for source in dialog["source"]]
    assert sources and set(sources) == {"as_of=2026-05-14.duckdb"}
    assert str(curated_lake[MAY_14].parent) not in full_page


# TC-062
def test_a_to_date_tiles_dialog_shows_both_queries_in_the_order_they_ran(curated):
    con = curated(MAY_14)
    tile = Tile(key="QTD", title="Orders, quarter to date", metric="completed_orders", period="quarter_to_date")
    (result,) = built(con, [tile], MAY_14).results
    dialog = dialog_of(result)
    period = direct(con, {"metric": "completed_orders", "from": "2026-04-01", "to": "2026-05-14"}, MAY_14)
    before = direct(con, {"metric": "completed_orders", "from": "2026-01-01", "to": "2026-02-14"}, MAY_14)
    assert period.params != before.params
    assert dialog["sql"] == [period.sql, before.sql]
    assert [shown_params(text) for text in dialog["params"]] == [as_shown(period.params), as_shown(before.params)]
    assert [table["rows"] for table in dialog["tables"]] == [[cells(row) for row in period.rows],
                                                             [cells(row) for row in before.rows]]
    (request,) = [json.loads(text) for text in dialog["request"]]
    assert (request["from"], request["to"]) == ("2026-04-01", "2026-05-14")


# V-1 (review CR-4): each of a to-date tile's two queries and two tables says in words which days it is for
def test_a_to_date_tiles_dialog_labels_the_period_and_the_comparison(curated):
    con = curated(MAY_14)
    tile = Tile(key="QTD", title="Orders, quarter to date", metric="completed_orders", period="quarter_to_date")
    (result,) = built(con, [tile], MAY_14).results
    dialog = dialog_of(result)
    period, comparison = "The period: 1 April to 14 May 2026", "The comparison: 1 January to 14 February 2026"
    assert dialog["which"] == [period, comparison, period, comparison]
    first, second = dialog["sql"]
    text = dialog["text"]
    assert text.index(period) < text.index(first) < text.index(comparison) < text.rindex(second)
    assert text.rindex(second) < text.index("Source:") < text.rindex(period) < text.rindex(comparison)
    (request,) = [json.loads(words) for words in dialog["request"]]
    assert request == {"metric": "completed_orders", "where": {}, "period": "quarter to date", "from": "2026-04-01",
                       "to": "2026-05-14", "comparison": {"from": "2026-01-01", "to": "2026-02-14"}}


# V-1: a tile that ran one query is as it was
def test_a_one_query_tiles_dialog_has_no_such_labels(curated):
    con = curated(MAY_14)
    whole = Tile(key="net_revenue", title="Net revenue", metric="net_revenue")
    # PA-6: the days before hold no data, so only the period's own query ran.
    alone = Tile(key="MTD", title="January to date", metric="net_revenue", period="month_to_date")
    (result,) = built(con, [whole], MAY_14).results
    (first_month,) = built(con, [alone], date(2026, 1, 20)).results
    assert len(result.queries) == 1 and len(first_month.queries) == 1
    for one in (result, first_month):
        dialog = dialog_of(one)
        assert dialog["which"] == [] and "comparison" not in dialog["text"].lower()
    assert json.loads(dialog_of(result)["request"][0]) == {
        "metric": "net_revenue", "where": {}, "period": "last complete month", "from": "2026-04-01",
        "to": "2026-04-30"}


# TC-063
def test_a_refused_tiles_dialog_says_no_query_ran_and_why(curated):
    tile = Tile(key="MTD", title="Orders, month to date", metric="completed_orders", period="month_to_date")
    (result,) = built(curated(MAY_14), [tile], MAY_14).results
    assert result.status == "refused" and result.message.startswith("No orders have arrived after 2026-04-30")
    dialog = dialog_of(result)
    (words,) = dialog["none"]
    assert words == f"No query ran for this tile. No data for this period: {result.message}"
    assert dialog["copy"] == [{"class": "copy", "type": "button", "disabled": None}]
    assert not dialog["sql"] and not dialog["params"] and not dialog["tables"] and not dialog["source"]
    assert json.loads(dialog["request"][0])["from"] == "2026-05-01"


# TC-063
@pytest.mark.parametrize("status, message, reason", [
    ("failed", "IOException", "The query failed: IOException"),
    ("not_yet", "No complete month yet", "No complete month yet"),
])
def test_a_failed_or_not_yet_tiles_dialog_says_no_query_ran_and_why(status, message, reason):
    dialog = dialog_of(made(status, message=message))
    assert dialog["none"] == [f"No query ran for this tile. {reason}"]
    assert dialog["copy"] == [{"class": "copy", "type": "button", "disabled": None}]
    assert not dialog["sql"] and not dialog["tables"]
    assert len(dialog["close"]) == 1 and "disabled" not in dialog["close"][0]


# TC-063: a tile whose period could not be worked out has no dates to show
def test_a_tile_without_a_period_still_has_a_dialog():
    failed = TileResult(tile=Tile(key="x", title="No period", metric="net_revenue"), period=None, status="failed",
                        message="ValueError")
    dialog = dialog_of(failed)
    assert dialog["heading"] == "No period · as of 2026-05-14"
    assert json.loads(dialog["request"][0]) == {"metric": "net_revenue", "where": {}}


# TC-064
@pytest.mark.parametrize("count, more", [(25, ["5 more"]), (21, ["1 more"]), (20, []), (1, [])])
def test_the_dialog_shows_the_first_20_rows_and_how_many_more(count, more):
    rows = [(f"row {number}", number) for number in range(count)]
    query = QueryResult("the query", ["name", "value"], rows, False, 0.0, params=["a"])
    dialog = dialog_of(made(value=0, queries=(query,)))
    (table,) = dialog["tables"]
    assert table["columns"] == ["name", "value"]
    assert table["rows"] == [cells(row) for row in rows[:20]]
    assert dialog["more"] == more


# TC-064, BA-10
def test_the_dialogs_rows_show_decimal_values_rounded_to_two_places():
    row = (1091527.329999999, 33.747231951924554, 12.5, 3.0, 501, date(2026, 4, 1), "33.747231951924554 as text",
           None, Decimal("2269.207065"), Decimal("7.5"), -0.004, True)
    query = QueryResult("the query", [f"c{number}" for number in range(len(row))], [row], False, 0.0,
                        params=[33.747231951924554])
    html = rendered(Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                              results=(made(value=1091527.329999999, queries=(query,)),)))
    (dialog,) = read_dialogs(html).values()
    (table,) = dialog["tables"]
    assert table["rows"] == [["1091527.33", "33.75", "12.5", "3.0", "501", "2026-04-01", "33.747231951924554 as text",
                              "None", "2269.21", "7.5", "0.0", "True"]]
    assert dialog["text"].count(ROUNDED) == 1
    # What Copy query copies, and the tile's own number, are as before.
    assert dialog["params"] == ["Parameters: [33.747231951924554]"]
    (tile,) = read_page(html).tiles
    assert tile["value"].strip() == "1,091,527.33"


# BA-10: with no rows there is nothing rounded to explain
def test_a_dialog_without_a_query_does_not_mention_rounding():
    assert ROUNDED not in dialog_of(made("refused", message="No orders have arrived"))["text"]


# TC-065
def test_every_tile_has_a_query_button_for_its_own_labelled_dialog(full_page):
    page, dialogs = read_page(full_page), read_dialogs(full_page)
    assert len(page.tiles) == 14 and [tile["hidden"] for tile in page.tiles].count(True) == 1
    buttons = [attributes for tag, attributes in page.elements
               if tag == "button" and "query" in attributes.get("class", "").split()]
    assert [button["aria-controls"] for button in buttons] == [f"{tile['id']}-query" for tile in page.tiles]
    assert all(button["aria-haspopup"] == "dialog" and button["type"] == "button" for button in buttons)
    assert list(dialogs) == [button["aria-controls"] for button in buttons]
    headings = {attributes["id"] for tag, attributes in page.elements if tag == "h2" and "id" in attributes}
    for dialog_id, dialog in dialogs.items():
        assert dialog["labelledby"] == f"{dialog_id}-title" and dialog["labelledby"] in headings
        assert dialog["heading"].endswith(" · as of 2026-05-14")
        assert len(dialog["copy"]) == 1 and len(dialog["close"]) == 1 and len(dialog["status"]) == 1
        assert dialog["status"] == [""], "the status line is empty until the script writes to it"
    ids = [attributes["id"] for _, attributes in page.elements if "id" in attributes]
    assert len(ids) == len(set(ids))
    # A card's own texts are not changed by its dialog: the dialogs sit outside the cards.
    assert all("No query ran" not in tile.get("note", "") for tile in page.tiles)


# TC-065: the full page's states
def test_the_full_page_holds_a_dialog_for_every_state(full_page):
    page, dialogs = read_page(full_page), read_dialogs(full_page)
    by_title = {tile["title"].strip(): dialogs[f"{tile['id']}-query"] for tile in page.tiles}
    assert len(by_title["Orders, quarter to date"]["sql"]) == 2
    assert by_title["Orders, month to date"]["none"] and not by_title["Orders, month to date"]["sql"]
    assert len(by_title["Gross revenue"]["sql"]) == 1, "a switched-off tile is in the page with its query (D-4)"
    emea = by_title["Net revenue, EMEA (see https://example.test)"]
    assert "EMEA" in shown_params(emea["params"][0])
    assert json.loads(emea["request"][0])["where"] == {"region": "EMEA"}


def lf(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


# TC-066
def test_the_page_carries_exactly_the_style_file_and_the_script_file(full_page):
    page = read_page(full_page)
    assert page.tags.count("style") == 1 and page.tags.count("script") == 1
    assert page.styles == [lf(STYLES_FILE)] and page.scripts == [lf(SCRIPT_FILE) + "\n" + lf(CHART_SCRIPT_FILE) + "\n" + lf(MOVED_SCRIPT_FILE)]
    assert ("script", {}) in page.head and ("style", {}) in page.head
    styles = page.styles[0]
    for value in ("#F7F8F5", "#DAEADF", "#23624F", "#202923", ":focus-visible"):
        assert value in styles, value
    assert "@media (max-width:" in styles


# TC-066, D-17
def test_the_script_is_short_and_holds_no_data(full_page):
    script = lf(SCRIPT_FILE)
    assert 0 < len(script.splitlines()) < 300
    page = read_page(full_page)
    assert len(page.tiles) == 14
    for name in METRICS:
        assert name not in script, name
    for tile in page.tiles:
        assert tile["title"].strip() not in script, tile["title"]
        if "value" in tile:
            assert tile["value"].strip() not in script, tile["value"]
    assert "2026" not in script and "as_of" not in script and "duckdb" not in script


# TC-067
def test_an_address_in_a_title_is_text_and_the_page_still_loads_nothing(full_page):
    page = read_page(full_page)
    assert "Net revenue, EMEA (see https://example.test)" in [tile["title"].strip() for tile in page.tiles]
    assert page.head[0] == ("meta", {"charset": "utf-8"})
    assert not set(page.tags) & {"link", "img", "iframe", "object", "embed", "base", "form", "a"}
    for name in page.attribute_names:
        assert name not in ("src", "href", "srcset", "action", "style") and not name.startswith("on"), name
    (style,) = page.styles
    for loader in ("url(", "@import", "@font-face"):
        assert loader not in style
    for tag, attributes in page.elements:
        if tag == "svg":
            assert not set(attributes) & {"xmlns", "href", "style", "xlink:href"}
