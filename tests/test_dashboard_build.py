"""Settings, automatic tiles, the period, the numbers and the plain page (dashboard-tile T-001).

TC-001 to TC-009, TC-012. Expected numbers come from a direct run_metric call (tests.dashboard_support.direct)
and expected dates are written by hand here, never taken from dashboard code.
"""

import ast
import os
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from harness import metric_data
from harness.config import ConfigError, Limits, Settings, load_config, load_settings
from harness.dashboard import BuildContext, build_dashboard
from harness.dashboard_periods import resolve_period
from harness.dashboard_tiles import Tile, load_tiles
from harness.metrics import load_metrics
from harness.sql_runner import connect
from tests.dashboard_support import (APRIL_30, MAY_14, METRICS, PROJECT_METRICS, REPO, UNSET_KEY, built_page,
                                     dashboard_project, direct, direct_row, lake_root, read_page, run_command)

APRIL = {"from": "2026-04-01", "to": "2026-04-30"}
MODULES = ("dashboard_tiles", "dashboard_periods", "dashboard", "dashboard_page", "dashboard_dialogs",
           "dashboard_panel", "dashboard_trends", "dashboard_charts", "dashboard_moved", "dashboard_moved_card")
# monitor E-6: the two card modules, and the two monitor modules they read the saved file through.
ALLOWED_HARNESS = {"config", "lake", "metrics", "metric_query", "metric_data", "sql_runner", "monitor_file",
                   "monitor_shape", *MODULES}
TWELFTH_METRIC = ('\n[gross_per_customer]\ndescription = "Gross revenue per active customer"\n'
                  'numerator = "gross_revenue"\ndenominator = "active_customers"\nunit = "currency"\n')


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
def pages(tmp_path, curated_lake, monkeypatch):
    """The pages the command builds as of both dates, read back: {as-of date: Page}."""
    project = (tmp_path / "project").resolve()
    dashboard_project(project, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(project)
    read = {}
    for day in (MAY_14, APRIL_30):
        assert run_command(monkeypatch, "dashboard", "--as-of", day.isoformat()) == 0
        read[day] = read_page(built_page(project, day).read_text(encoding="utf-8"))
    return read


def refuse(*arguments, **named):
    raise AssertionError("the environment was read")


def formatted(value, unit: str) -> str:
    """R-005's formats, written out here from the spec."""
    if unit == "currency":
        return f"{float(value):,.2f}"
    if unit == "percent":
        return f"{float(value):.1f}%"
    return f"{int(value):,}"


# TC-001
@pytest.mark.parametrize("text, lake, max_steps", [
    (None, None, 20),
    ('[lake]\nroot = "elsewhere/lake"\n[limits]\nmax_steps = 4\n', "elsewhere/lake", 4),
    ('default_model = "keyed"\n[models.keyed]\nprovider = "openai_compatible"\nmodel = "m"\n'
     f'api_key_env = "{UNSET_KEY}"\n', "data/lake", 20),
])
def test_settings_are_loaded_without_a_profile_or_a_key(monkeypatch, tmp_path, curated_lake, text, lake, max_steps):
    config_file = dashboard_project(tmp_path, curated_lake)
    if text:
        config_file.write_text(text)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    with monkeypatch.context() as patch:
        patch.setattr(os.environ, "get", refuse)
        patch.setattr(os, "getenv", refuse)
        settings = load_settings(config_file)
    assert type(settings) is Settings and type(settings.limits) is Limits
    assert settings.root == tmp_path.resolve() and settings.limits.max_steps == max_steps
    assert settings.lake_root == (tmp_path.resolve() / lake if lake else lake_root(curated_lake))


# TC-001
def test_load_config_gives_the_same_three_values(monkeypatch, tmp_path, curated_lake):
    config_file = dashboard_project(tmp_path, curated_lake)
    config_file.write_text(config_file.read_text() + "[limits]\npreview_rows = 7\n")
    settings = load_settings(config_file)
    monkeypatch.setenv(UNSET_KEY, "sk-test-SECRET")
    config = load_config(config_file)
    assert (config.root, config.lake_root, config.limits) == (settings.root, settings.lake_root, settings.limits)
    assert settings.limits.preview_rows == 7


# TC-002
@pytest.mark.parametrize("text, names", [(None, ["harness.toml"]),
                                         ("default_model = \n", ["harness.toml", "line 1"]),
                                         ("[limits]\nmax_stepz = 4\n", ["harness.toml", "max_stepz"]),
                                         ("limits = 5\n", ["harness.toml", "limits"])])
def test_a_missing_or_bad_settings_file_is_a_one_line_config_error(tmp_path, text, names):
    config_file = tmp_path / "harness.toml"
    if text is not None:
        config_file.write_text(text)
    with pytest.raises(ConfigError) as caught:
        load_settings(config_file)
    message = str(caught.value)
    assert "\n" not in message and all(name in message for name in names)


# Review CR-14: "must be a table" names the file for a command that needs a model too
@pytest.mark.parametrize("text, name", [('lake = "x"\n', "lake"), ("limits = 5\n", "limits")])
def test_a_section_that_is_not_a_table_names_the_file_for_every_command(monkeypatch, tmp_path, curated_lake, text, name):
    config_file = dashboard_project(tmp_path, curated_lake)
    config_file.write_text(text + config_file.read_text().split("[lake]")[0])
    monkeypatch.setenv(UNSET_KEY, "sk-test-SECRET")
    expected = f"harness.toml: {name} must be a table, written as [{name}]."
    for load in (load_settings, load_config):
        with pytest.raises(ConfigError) as caught:
            load(config_file)
        assert str(caught.value) == expected, load.__name__


# Review CR-14: the [limits] messages are as they were, with the file's name only where it already was
def test_a_limits_message_keeps_its_wording_for_each_command(monkeypatch, tmp_path, curated_lake):
    config_file = dashboard_project(tmp_path, curated_lake)
    config_file.write_text(config_file.read_text() + "[limits]\nmax_stepz = 4\n")
    monkeypatch.setenv(UNSET_KEY, "sk-test-SECRET")
    with pytest.raises(ConfigError) as for_ask:
        load_config(config_file)
    with pytest.raises(ConfigError) as for_dashboard:
        load_settings(config_file)
    assert str(for_ask.value).startswith("[limits] has unknown settings: max_stepz.")
    assert str(for_dashboard.value) == f"harness.toml: {for_ask.value}"


# TC-003
def test_the_last_arrival_day_of_a_source_table(curated):
    for day in (MAY_14, APRIL_30):
        assert metric_data.last_arrival(curated(day), "orders") == date(2026, 4, 30)
        assert type(metric_data.last_arrival(curated(day), "orders")) is date
    assert metric_data.last_arrival(curated(MAY_14), "nosuch") is None


# TC-004
def test_every_metric_gets_an_automatic_tile_in_file_order(tmp_path):
    tiles = load_tiles(tmp_path / "dashboard.toml", METRICS)
    assert [tile.metric for tile in tiles] == list(METRICS) and len(tiles) == 11
    for tile in tiles:
        assert type(tile) is Tile
        assert (tile.source, tile.enabled, tile.period, tile.problem) == ("automatic", True, "last_complete_month", "")
        assert tile.where == {}
    titles = {tile.metric: tile.title for tile in tiles}
    assert titles["net_revenue"] == "Net revenue" and titles["refund_rate"] == "Refund rate"
    assert titles["average_order_value"] == "Average order value"
    assert len({tile.key for tile in tiles}) == 11


# TC-004
def test_a_twelfth_metric_gets_a_twelfth_tile(tmp_path):
    (tmp_path / "metrics.toml").write_text(PROJECT_METRICS.read_text() + TWELFTH_METRIC)
    tiles = load_tiles(tmp_path / "dashboard.toml", load_metrics(tmp_path / "metrics.toml"))
    assert len(tiles) == 12 and tiles[-1].title == "Gross per customer"


# TC-005
@pytest.mark.parametrize("as_of, month, label, before, before_label", [
    (MAY_14, (date(2026, 4, 1), date(2026, 4, 30)), "April 2026", (date(2026, 3, 1), date(2026, 3, 31)), "March 2026"),
    (APRIL_30, (date(2026, 4, 1), date(2026, 4, 30)), "April 2026", (date(2026, 3, 1), date(2026, 3, 31)),
     "March 2026"),
    (date(2026, 4, 29), (date(2026, 3, 1), date(2026, 3, 31)), "March 2026",
     (date(2026, 2, 1), date(2026, 2, 28)), "February 2026"),
    (date(2027, 1, 31), (date(2027, 1, 1), date(2027, 1, 31)), "January 2027",
     (date(2026, 12, 1), date(2026, 12, 31)), "December 2026"),
    (date(2027, 1, 30), (date(2026, 12, 1), date(2026, 12, 31)), "December 2026",
     (date(2026, 11, 1), date(2026, 11, 30)), "November 2026"),
])
def test_the_last_complete_month(as_of, month, label, before, before_label):
    (tile,) = [tile for tile in load_tiles(Path("no-such-file"), METRICS) if tile.metric == "net_revenue"]
    period = resolve_period(tile, as_of)
    assert (period.start, period.end) == month and period.label == label
    assert period.kind == "last complete month" and period.every == "month"
    assert (period.previous_start, period.previous_end) == before and period.previous_label == before_label


# TC-006
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_every_tile_equals_the_metric_layer(curated, curated_lake, as_of):
    con = curated(as_of)
    tiles = load_tiles(Path("no-such-file"), METRICS)
    dashboard = build_dashboard(con, tiles, METRICS, BuildContext(as_of, Limits(), curated_lake[as_of].name))
    # T-002 orders the results by size of change (R-006), so every tile is there once, in any order.
    assert sorted((result.tile for result in dashboard.results), key=lambda tile: tile.key) == sorted(
        tiles, key=lambda tile: tile.key)
    assert (dashboard.as_of, dashboard.last_arrival) == (as_of, date(2026, 4, 30))
    assert dashboard.curated_name == f"as_of={as_of.isoformat()}.duckdb"
    for result in dashboard.results:
        request = {"metric": result.tile.metric, **APRIL, "every": "month", "compare": "previous"}
        row = direct_row(con, request, as_of)
        assert row["value"] is not None and row["percent_change"] is not None
        assert (result.value, result.change, result.percent_change) == (
            row["value"], row["change"], row["percent_change"])
        assert result.status == "ok" and len(result.queries) == 1
        assert result.queries[0].sql == direct(con, request, as_of).sql
        assert (result.period.start, result.period.end) == (date(2026, 4, 1), date(2026, 4, 30))


# TC-007
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_each_card_shows_its_title_value_period_and_as_of_date(pages, curated, as_of):
    tiles = pages[as_of].tiles
    assert [tile["id"] for tile in tiles] == [f"t{number}" for number in range(1, 12)]
    # T-002 orders the cards by size of change (R-006): every title is there once, and each card is
    # checked against its own metric.
    assert sorted(tile["title"].strip() for tile in tiles) == sorted(
        name.replace("_", " ").capitalize() for name in METRICS)
    for tile in tiles:
        metric = METRICS[tile["title"].strip().lower().replace(" ", "_")]
        row = direct_row(curated(as_of), {"metric": metric.name, **APRIL, "every": "month", "compare": "previous"},
                         as_of)
        assert tile["value"].strip() == formatted(row["value"], metric.unit)
        assert tile["period"].strip() == "April 2026 (last complete month)"
        assert tile["asof"].strip() == f"As of {as_of.isoformat()}"
        assert tile["status"] == "ok" and not tile["hidden"]


# TC-007: the three formats, on figures written by hand
def test_values_are_formatted_by_unit():
    from harness.dashboard_page import format_value

    assert format_value(1234567.891, "currency") == "1,234,567.89"
    assert format_value(7.26, "percent") == "7.3%"
    assert format_value(12.34, "percent") == "12.3%"
    assert format_value(1234, "count") == "1,234"
    assert format_value(0, "currency") == "0.00"


# Review CR-11: a small negative value that rounds to zero is shown without a minus sign
def test_a_value_that_rounds_to_zero_has_no_minus_sign():
    from harness.dashboard_page import format_value

    assert format_value(-0.004, "currency") == "0.00"
    assert format_value(-0.04, "percent") == "0.0%"
    assert format_value(-0.4, "count") == "0"
    assert format_value(Decimal("-0.004"), "currency") == "0.00"
    # A value that does not round to zero keeps its sign and its digits.
    assert format_value(-0.006, "currency") == "-0.01"
    assert format_value(-1234.5, "count") == "-1,234"
    assert format_value(Decimal("1234567.891"), "currency") == "1,234,567.89"


# TC-008
@pytest.mark.parametrize("as_of, command", [
    (MAY_14, "python -m pydantic_agent dashboard --as-of 2026-05-14"),
    (APRIL_30, "python -m pydantic_agent dashboard --as-of 2026-04-30"),
])
def test_the_header_names_both_dates_the_count_and_the_command(pages, as_of, command):
    header = pages[as_of].texts["built"]
    assert f"As of {as_of.isoformat()}" in header
    assert "orders last arrived 2026-04-30" in header
    assert "11 of 11 tiles shown" in header
    assert command in header


# TC-009
@pytest.mark.parametrize("module", MODULES)
def test_a_dashboard_module_holds_no_sql_and_imports_only_what_it_may(module):
    source = (REPO / "harness" / f"{module}.py").read_text(encoding="utf-8")
    assert "select" not in source.lower()
    assert "duckdb.connect" not in source
    assert len(source.splitlines()) <= 300
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names = [f"{node.module}.{alias.name}" if node.module == "harness" else node.module
                     for alias in node.names]
        else:
            continue
        for name in names:
            top, _, rest = name.partition(".")
            if top == "harness":
                assert rest.split(".")[0] in ALLOWED_HARNESS, name
            else:
                assert top in sys.stdlib_module_names or top == "duckdb", name


# TC-012
@pytest.mark.parametrize("as_of", [MAY_14, APRIL_30])
def test_the_page_loads_nothing_from_outside_itself(pages, as_of):
    page = pages[as_of]
    assert page.head[0] == ("meta", {"charset": "utf-8"})
    # T-004 gives the page its one script, copied in and named by hash in the policy (D-18, D-19), so "script"
    # left this list; tests/test_dashboard_page.py (TC-066) and test_dashboard_security.py (TC-SEC-04) pin it.
    assert not set(page.tags) & {"link", "img", "iframe", "object", "embed", "base", "form", "a"}
    assert page.tags.count("script") == 1
    for name in page.attribute_names:
        assert name not in ("src", "href", "srcset", "action", "style") and not name.startswith("on"), name
    (style,) = page.styles
    assert style.strip() and style == (REPO / "harness" / "dashboard_page.css").read_text(encoding="utf-8")
    for loader in ("url(", "@import", "@font-face"):
        assert loader not in style
    # T-002 puts the largest change first (R-006), so the first card is no longer always net revenue.
    assert page.texts["t1-title"] == page.tiles[0]["title"]
    assert page.texts["t1-title"] in [name.replace("_", " ").capitalize() for name in METRICS]
