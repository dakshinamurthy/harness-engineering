"""The review fix round of the monitor: one or more tests per finding CR-1 to CR-13 and the arbiter's A-3.

See .sdlc/monitor/review-code.md and the "Review fix round" section of .sdlc/monitor/tasks.md. Expected numbers
come from the metric layer (`direct`) or from hand-built months whose arithmetic is written out here.
"""

import ast
import json
import re
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from harness import dashboard_moved, monitor_settings, monitor_shape
from harness.config import ConfigError, Limits
from harness.dashboard import OK, Dashboard, TileResult
from harness.dashboard_page import render_page
from harness.dashboard_periods import last_complete_month
from harness.dashboard_tiles import Tile
from harness.lake import LakeError
from harness.loop import RunResult
from harness.metric_query import run_metric
from harness.monitor_golden import GoldenError, case_question
from harness.monitor_rows import find_rows
from harness.monitor_settings import MonitorSettings
from harness.monitor_shape import Row, Saved, Why, as_record
from harness.monitor_why import NOT_PLAIN_TEXT, VANISHED, plan
from harness.sql_runner import QueryRejected, QueryResult, connect
from tests.dashboard_support import METRICS, REPO, run_command
from tests.monitor_support import (APRIL_15, SMALL_AS_OF, answered, april_15_lake,  # noqa: F401
                                   canned_version, failed, monitor_project, month_values, run_version, small_lake)
from tests.test_dashboard_moved import MARCH, card_of, notes, page, why_cell
from tests.test_dashboard_moved import with_rows as card_with_rows
from tests.test_dashboard_moved_order import HAND_ROWS, hand_dashboard, marks_of, result
from tests.test_dashboard_moved_order import with_rows as order_with_rows
from tests.test_monitor_explain import ARGS, keyed, saved_of  # noqa: F401
from tests.test_monitor_file import row, saved
from tests.test_monitor_golden import by_id, golden_copy, many_cases, record_of
from tests.test_monitor_rows import WIDE, orders_of

COUNTRIES = ("DE", "FR", "GB", "ES", "IT", "NL")


def capped_runner(con, limits: Limits):
    def run(request):
        return run_metric(con, request, METRICS, SMALL_AS_OF, limits)
    return run


# --- CR-1: a result cut by the row cap stops the finder ---

def steady_lake(tmp_path):
    orders = []
    for country in COUNTRIES:
        orders += orders_of("2026-01", "web", country, [(100, 1)]) + orders_of("2026-02", "web", country, [(100, 1)])
    return small_lake(tmp_path / "lake", SMALL_AS_OF, orders)


def test_cr1_a_steady_lake_has_no_rows_under_the_default_cap(tmp_path):
    con = connect(steady_lake(tmp_path))
    try:
        found = find_rows(capped_runner(con, Limits()), METRICS, last_complete_month(SMALL_AS_OF), WIDE)
    finally:
        con.close()
    assert found.rows == []


def test_cr1_a_result_cut_by_max_rows_fetched_stops_with_a_refusal_naming_it(tmp_path):
    con = connect(steady_lake(tmp_path))
    try:
        with pytest.raises(QueryRejected, match="max_rows_fetched"):
            find_rows(capped_runner(con, Limits(max_rows_fetched=8)), METRICS, last_complete_month(SMALL_AS_OF), WIDE)
    finally:
        con.close()


def test_cr1_the_command_exits_1_and_saves_nothing_when_a_result_is_cut(tmp_path, monkeypatch, capsys):
    lake = steady_lake(tmp_path)
    config_file = monitor_project(tmp_path / "project", lake.parent.parent)
    config_file.write_text(config_file.read_text() + "[limits]\nmax_rows_fetched = 8\n")
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain",
                       "--as-of", SMALL_AS_OF.isoformat()) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and "max_rows_fetched" in captured.err
    assert not (tmp_path / "project" / "monitor").exists()


# --- CR-2: finished answers are kept when a config or lake error stops the run ---

@pytest.mark.parametrize("error, code", [(LakeError("the lake went away"), 1), (ConfigError("metrics.toml: bad"), 2)])
def test_cr2_the_finished_answer_is_saved_before_the_error_goes_on(keyed, monkeypatch, capsys, error, code):  # noqa: F811
    version, calls = canned_version([answered(), error])
    assert run_version(monkeypatch, version, "--config", keyed, *ARGS) == code
    assert len(calls) == 2 and capsys.readouterr().err.count("\n") == 1
    states = [saved_row["why"]["state"] for saved_row in saved_of(keyed)["rows"]]
    assert states == ["explained"] + ["not_explained"] * 9


def test_cr2_an_answer_of_an_unexpected_shape_is_one_failed_row_not_a_traceback(keyed, monkeypatch, capsys):  # noqa: F811
    odd = RunResult(status="answered", answer={"caveats": []})
    version, calls = canned_version([odd, answered(), answered(), answered(), answered()])
    assert run_version(monkeypatch, version, "--config", keyed, *ARGS) == 0
    printed = capsys.readouterr()
    assert len(calls) == 5 and "Traceback" not in printed.err and "KeyError" in printed.err
    rows = saved_of(keyed)["rows"]
    assert (rows[0]["why"]["state"], rows[0]["why"]["text"]) == ("failed", "unexpected error (KeyError)")
    assert [saved_row["why"]["state"] for saved_row in rows[1:5]] == ["explained"] * 4


@pytest.mark.parametrize("error, code", [(LakeError("the lake went away"), 1), (ConfigError("metrics.toml: bad"), 2)])
def test_cr2_the_golden_run_records_finished_cases_before_the_error_goes_on(keyed, monkeypatch, capsys,  # noqa: F811
                                                                           error, code):
    version, calls = canned_version([answered(), error])
    assert run_version(monkeypatch, version, "--config", keyed, "monitor", "--golden", golden_copy(keyed.parent)) == code
    assert len(calls) == 2
    record = record_of(keyed)
    assert record["status"] == "incomplete"
    outcomes = [case["outcome"] for case in record["cases"][:6]]
    assert outcomes == ["explained", "not asked", "not asked", "not asked", "not asked", "not asked"]
    assert record["cases"][0]["headline"] == 42.5


def test_cr2_a_golden_answer_of_an_unexpected_shape_is_one_failed_case(keyed, monkeypatch, capsys):  # noqa: F811
    odd = RunResult(status="answered", answer={"caveats": []})
    version, _ = canned_version([odd] + [answered()] * 5)
    assert run_version(monkeypatch, version, "--config", keyed, "monitor", "--golden", golden_copy(keyed.parent)) == 0
    assert "Traceback" not in capsys.readouterr().err
    cases = record_of(keyed)["cases"]
    assert (cases[0]["outcome"], cases[0]["text"]) == ("failed", "unexpected error (KeyError)")
    assert [case["outcome"] for case in cases[1:6]] == ["explained"] * 5


# --- CR-3: a failed row shows a fixed phrase by kind; the full reason stays in the saved file ---

@pytest.mark.parametrize("reason, phrase", [
    ("Answer rejected 3 times. Last reason: these figures are not in the results of ['q1']: 987,654.32.",
     "The agent's answer did not pass the checks."),
    ("Step budget of 20 used up without an accepted answer.", "The run stopped at a limit."),
    ("6 failed tool calls; stopping.", "The run stopped at a limit."),
    ("The model kept stopping without submitting an answer.", "The run stopped at a limit."),
    ("Can't reach http://localhost:11434. Is the local server running?", "The model could not be reached."),
    ("Can't reach the Anthropic API: timed out", "The model could not be reached."),
    ("Anthropic API error 529: overloaded (after 3 retries)", "The model could not be reached."),
    ("Model server error 500: boom", "The model could not be reached."),
    ("No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.", "The model could not be reached."),
    ("PydanticAI stopped the run: deadline", "The model could not be reached."),
    ("The model declined the request.", "The model declined the request."),
    ("unexpected error (RuntimeError)", "Unexpected error."),
    ("TimeoutError", "Unexpected error."),
])
def test_cr3_a_failed_row_shows_a_fixed_phrase_by_kind(reason, phrase):
    cell = why_cell(Why(state="failed", text=reason))
    assert cell["why-status"] == [f"Explanation failed. {phrase}"] and "by" not in cell
    assert "987,654.32" not in " ".join(cell["why-status"])


def test_cr3_a_rejected_answer_shows_the_phrase_and_the_saved_file_keeps_the_reason(keyed, monkeypatch,  # noqa: F811
                                                                                   capsys):
    from tests.test_monitor_explain import page_of
    reason = "Answer rejected 3 times. Last reason: these figures are not in the results of ['q1']: 987,654.32."
    version, _ = canned_version([failed(reason)] + [answered()] * 4)
    assert run_version(monkeypatch, version, "--config", keyed, *ARGS) == 0
    assert saved_of(keyed)["rows"][0]["why"]["text"] == reason
    html = page_of(monkeypatch, keyed, capsys)
    assert card_of(html).rows["m1"]["why-status"] == ["Explanation failed. The agent's answer did not pass the checks."]
    assert "987,654.32" not in html


# --- CR-4: one ask-each loop and one profile loader ---

def source(name: str) -> str:
    return (REPO / "harness" / f"{name}.py").read_text(encoding="utf-8")


def called(name: str) -> set:
    names = set()
    for node in ast.walk(ast.parse(source(name))):
        if isinstance(node, ast.Call):
            function = node.func
            names.add(function.attr if isinstance(function, ast.Attribute) else getattr(function, "id", ""))
    return names


def test_cr4_only_monitor_why_calls_ask_and_load_config():
    for name in ("monitor", "monitor_golden"):
        assert "ask" not in called(name) and "load_config" not in called(name), name
        assert "load_profile" in called(name), name
    assert "ask_each" in called("monitor_golden") and "explain" in called("monitor")
    assert {"ask", "load_config", "ask_each"} <= called("monitor_why")


def test_cr4_an_unknown_profile_is_one_line_and_exit_2_in_both_runs(keyed, monkeypatch, capsys):  # noqa: F811
    version, calls = canned_version([answered()] * 6)
    assert run_version(monkeypatch, version, "--config", keyed, "--model", "nope", *ARGS) == 2
    assert run_version(monkeypatch, version, "--config", keyed, "--model", "nope", "monitor", "--golden",
                       golden_copy(keyed.parent)) == 2
    err = capsys.readouterr().err
    assert calls == [] and err.count("\n") == 2 and "Traceback" not in err


# --- CR-5: amounts the metric layer gives as Decimal are saved as numbers ---

def test_cr5_decimal_amounts_are_saved_as_floats(tmp_path, april_15_lake, monkeypatch, capsys):  # noqa: F811
    from harness import metric_query
    real = metric_query.run_metric

    def run(con, request, metrics, as_of, limits):
        found = real(con, request, metrics, as_of, limits)
        if request["metric"] == "net_revenue":
            found.rows = [tuple(Decimal(str(value)) if type(value) is float else value for value in row_values)
                          for row_values in found.rows]
        return found
    config_file = monitor_project(tmp_path / "project", april_15_lake.parent.parent)
    monkeypatch.setattr("harness.metric_query.run_metric", run)
    (tmp_path / "project" / "dashboard.toml").write_text("[monitor]\nmax_rows = 50\nrows_per_metric = 10\n")
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    assert "Traceback" not in capsys.readouterr().err
    saved_rows = json.loads((tmp_path / "project" / "monitor" / "as_of=2026-04-15.json").read_text())["rows"]
    con = connect(april_15_lake)
    try:
        months = month_values(con, APRIL_15, "net_revenue")[""]
    finally:
        con.close()
    (whole,) = [saved_row for saved_row in saved_rows if saved_row["metric"] == "net_revenue" and not saved_row["slice"]]
    assert whole["previous_value"] == pytest.approx(months["previous"]["value"], rel=1e-12)
    assert whole["value"] == pytest.approx(months["value"]["value"], rel=1e-12)


def test_cr5_a_rows_numbers_are_floats_when_the_run_gives_decimals():
    period = last_complete_month(SMALL_AS_OF)

    def run(request):
        if request["metric"] != "net_revenue" or "slice_by" in request:
            return QueryResult("q", ["period", "value"], [], False, 0.0)
        return QueryResult("q", ["period", "value"], [(period.previous_start, Decimal("100.00")),
                                                      (period.start, Decimal("150.50"))], False, 0.0)
    (found,) = find_rows(run, METRICS, period, WIDE).rows
    numbers = (found.value, found.previous_value, found.change, found.percent_change, found.share, found.weight)
    assert all(type(number) is float for number in numbers)
    assert (found.previous_value, found.value, found.percent_change) == (100.0, 150.5, 50.5)


# --- CR-6: a row's icon prefers the metric's own tile ---

def own_tile_dashboard(own_enabled=True) -> Dashboard:
    extra = TileResult(tile=Tile(key="entry 1", title="Net revenue EMEA", metric="net_revenue", position=1),
                       period=MARCH, status=OK, value=120.0, change=20.0, percent_change=20.0)
    own = TileResult(tile=Tile(key="net_revenue", title="Net revenue", metric="net_revenue", enabled=own_enabled),
                     period=MARCH, status=OK, value=110.0, change=10.0, percent_change=10.0)
    return Dashboard(as_of=APRIL_15, last_arrival=APRIL_15, curated_name="as_of=2026-04-15.duckdb",
                     results=(extra, own))


def test_cr6_the_icon_points_at_the_metrics_own_tile_when_it_is_shown():
    moved = order_with_rows([row("net_revenue")])
    assert dashboard_moved.pointers(own_tile_dashboard(), moved).tiles == {"net_revenue": ("t2", "Net revenue")}


def test_cr6_else_the_icon_points_at_the_first_shown_tile_of_the_metric():
    moved = order_with_rows([row("net_revenue")])
    pointed = dashboard_moved.pointers(own_tile_dashboard(own_enabled=False), moved)
    assert pointed.tiles == {"net_revenue": ("t1", "Net revenue EMEA")}


# --- CR-7: header scope; a rows button moves focus to the first highlighted row ---

def test_cr7_column_headers_and_row_headers_have_scope():
    html = page(card_with_rows(row(), row("gross_revenue", slice_name="country", value_of_slice="DE")))
    card = html[html.index('<section class="moved"'):html.index("</section>", html.index('<section class="moved"'))]
    heads = re.findall(r"<th(?: [^>]*)?>", card)
    columns = [head for head in heads if 'class="metric"' not in head]
    rows = [head for head in heads if 'class="metric"' in head]
    assert len(columns) == 7 and all('scope="col"' in head for head in columns)
    assert len(rows) == 2 and all('scope="row"' in head for head in rows)


def test_cr7_only_the_first_row_of_each_rows_button_takes_focus_and_the_card_none():
    moved = order_with_rows(HAND_ROWS)
    from harness.dashboard_moved import moved_first
    html = render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved)
    marks = marks_of(html)
    # completed_orders m1, gross_revenue m2 (and m5), refund_amount m3, net_revenue m4: each has a rows button.
    assert sorted(marks.tabindex) == ["m1", "m2", "m3", "m4", "t1", "t2", "t5"]
    assert '<section class="moved" id="moved" data-status="rows" aria-label="What moved">' in html


def test_cr7_a_row_whose_metric_has_no_tile_takes_no_focus():
    moved = order_with_rows([row("cancelled_orders", weight=50.0)])
    from harness.dashboard_moved import moved_first
    marks = marks_of(render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved))
    assert marks.tabindex == []


def test_cr7_the_script_moves_focus_to_the_first_highlighted_row_not_the_card():
    script = (REPO / "harness" / "dashboard_moved.js").read_text(encoding="utf-8")
    assert 'getElementById("moved")' not in script
    assert re.search(r"const rows = button\.getAttribute\(\"data-rows\"\)\.split\(\" \"\);\n\s+highlightOnly\(rows\);"
                     r"\n\s+document\.getElementById\(rows\[0\]\)\.focus\(\);", script)


# --- CR-8: one copy of the ranges, of the "where" words and of the amount ---

def test_cr8_the_settings_ranges_are_the_shapes_own():
    assert monitor_settings.RANGES is monitor_shape.SETTING_RANGES
    assert monitor_settings.COUNTS is monitor_shape.SETTING_COUNTS
    assert "(0, 1000)" not in source("monitor_settings")


def test_cr8_where_words():
    assert monitor_shape.where_words(row()) == "whole metric"
    assert monitor_shape.where_words(row(slice_name="country", value_of_slice="DE")) == "country = DE"
    for name in ("monitor", "dashboard_moved_card"):
        assert "where_words" in called(name) and "def _where" not in source(name), name


@pytest.mark.parametrize("value, unit, words", [(None, "currency", "No rows"), (3.666, "percent", "3.67%"),
                                                (27.0, "count", "27"), (1234.5, "count", "1,234"),
                                                (1234.5, "currency", "1,234.50"), (-0.5, "currency", "-0.50")])
def test_cr8_one_amount_for_the_printed_line_and_the_question(value, unit, words):
    from harness.monitor_why import amount_words
    assert amount_words(value, unit) == words
    assert "amount_words" in called("monitor") and "def _amount" not in source("monitor")
    assert "def _number" not in source("monitor_why")


# --- CR-9: the note says what the count holds ---

@pytest.mark.parametrize("count, words", [
    (1, "1 value with nothing, or zero, the month before was left out."),
    (2, "2 values with nothing, or zero, the month before were left out.")])
def test_cr9_the_note_names_values_with_nothing_or_zero_the_month_before(count, words):
    rule = notes(card_with_rows(row(), new_values_left_out=count))[0]
    assert words in rule and "new value" not in rule


def test_cr9_the_readme_uses_the_new_words():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "new values were left out" not in readme and "new value was left out" not in readme


# --- CR-10: the gaps the mutation check showed ---

def test_cr10_the_golden_runs_printed_line_is_cleaned_and_capped(keyed, monkeypatch, capsys):  # noqa: F811
    long_text = "Germany \x1b[2J" + "x" * 1000
    version, _ = canned_version([answered(text=long_text)] * 6)
    assert run_version(monkeypatch, version, "--config", keyed, "monitor", "--golden", golden_copy(keyed.parent)) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("GD-301: ")]
    assert len(lines) == 1 and lines[0].isprintable() and len(lines[0]) <= 300


def whole_net_revenue(previous, value):
    period = last_complete_month(SMALL_AS_OF)

    def run(request):
        if request["metric"] != "net_revenue" or "slice_by" in request:
            return QueryResult("q", ["period", "value"], [], False, 0.0)
        return QueryResult("q", ["period", "value"], [(period.previous_start, previous), (period.start, value)],
                           False, 0.0)
    return run, period


@pytest.mark.parametrize("value, kept", [(110.0, True), (109.99, False), (90.0, True), (90.01, False)])
def test_cr10_a_change_of_exactly_the_threshold_is_a_row(value, kept):
    run, period = whole_net_revenue(100.0, value)
    found = find_rows(run, METRICS, period, MonitorSettings())
    assert bool(found.rows) == kept


@pytest.mark.parametrize("metric_title, key, text", [("refund rate", "previous_value", "3.66"),
                                                     ("net revenue", "value", "76,369.29%")])
def test_cr10_a_golden_numbers_percent_must_match_the_metrics_unit(metric_title, key, text):
    case = json.loads(json.dumps(by_id("GD-301")))
    case["inputs"].update({"metric_title": metric_title, "slice": "", "value_of_slice": ""})
    if metric_title == "refund rate":
        case["inputs"].update({"previous_value": "3.66%", "value": "6.09%"})
    case["inputs"][key] = text
    with pytest.raises(GoldenError, match=key):
        case_question(case, METRICS)


# --- CR-11: a row refused for its numbers has its own reason ---

def test_cr11_a_row_whose_numbers_cannot_be_written_gets_its_own_reason():
    from harness.monitor_why import NUMBERS_NOT_WRITTEN
    rows = [row(previous_value=float("inf")), row(slice_name="country", value_of_slice="DE", value=float("nan")),
            row(slice_name="country", value_of_slice="two\nlines"), replace(row(), value=None)]
    asking = plan(rows, ["", "DE", "two\nlines", ""], ("February 2026", "March 2026"), 4)
    assert asking.sends == []
    assert [asking.unsent[number].text for number in (1, 2, 3, 4)] == [NUMBERS_NOT_WRITTEN, NUMBERS_NOT_WRITTEN,
                                                                       NOT_PLAIN_TEXT, VANISHED]
    assert NUMBERS_NOT_WRITTEN == "its numbers cannot be written in a question"


# --- CR-13: small points ---

def test_cr13_one_row_and_one_golden_question_are_singular(tmp_path, april_15_lake, monkeypatch, capsys):  # noqa: F811
    from tests.test_monitor_explain import project
    config_file = project(tmp_path / "project", april_15_lake, "[monitor]\nexplain_rows = 1\n")
    monkeypatch.chdir(tmp_path / "project")
    version, _ = canned_version([answered()] * 2)
    assert run_version(monkeypatch, version, "--config", config_file, *ARGS) == 0
    assert "Asking the agent about 1 row with keyed (m); at most 80 model calls." in capsys.readouterr().out.splitlines()
    path = golden_copy(tmp_path / "project", many_cases(1))
    assert run_version(monkeypatch, version, "--config", config_file, "monitor", "--golden", path) == 0
    assert "Asking the agent 1 golden question with keyed (m); at most 80 model calls." in \
        capsys.readouterr().out.splitlines()


def test_cr13_an_unchanged_value_is_never_a_row_even_at_threshold_zero():
    run, period = whole_net_revenue(100.0, 100.0)
    assert find_rows(run, METRICS, period, MonitorSettings(threshold_percent=0)).rows == []


def test_cr13_the_printed_change_has_the_sign_of_the_change_from_a_negative_amount(capsys):
    from harness.monitor import _print_rows
    rising = Row(metric="net_revenue", unit="currency", slice="", value_of_slice="", value=-50.0,
                 previous_value=-100.0, change=50.0, percent_change=-50.0, share=1, weight=50.0)
    _print_rows((rising,))
    assert capsys.readouterr().out == "1. net_revenue · whole metric · -100.00 → -50.00 · +50.0% · not explained\n"


# --- A-3: a NULL or empty slice value is skipped and counted ---

def blank_slices_run():
    period = last_complete_month(SMALL_AS_OF)

    def run(request):
        if request["metric"] != "net_revenue":
            return QueryResult("q", ["period", "value"], [], False, 0.0)
        if "slice_by" not in request:
            return QueryResult("q", ["period", "value"], [(period.previous_start, 400.0), (period.start, 600.0)],
                               False, 0.0)
        name = request["slice_by"][0]
        return QueryResult("q", ["period", name, "value"],
                           [(period.previous_start, "DE", 200.0), (period.start, "DE", 400.0),
                            (period.previous_start, None, 100.0), (period.start, None, 100.0),
                            (period.previous_start, "", 100.0), (period.start, "", 100.0)], False, 0.0)
    return run, period


def test_a3_a_null_or_empty_slice_value_is_skipped_and_counted():
    run, period = blank_slices_run()
    found = find_rows(run, METRICS, period, WIDE)
    slices = len(METRICS["net_revenue"].slice_by)
    assert found.blank_values_left_out == 2 * slices
    assert {saved_row.value_of_slice for saved_row in found.rows} == {"", "DE"}


def test_a3_the_count_is_saved_read_back_and_named_on_the_card(tmp_path):
    from harness.monitor_file import read, save
    from tests.test_monitor_file import EXPECTED
    kept = saved(blank_values_left_out=3)
    assert as_record(kept)["blank_values_left_out"] == 3
    save(tmp_path, kept, EXPECTED)
    assert read(tmp_path, EXPECTED).saved.blank_values_left_out == 3
    rule = notes(card_with_rows(row(), blank_values_left_out=3))[0]
    assert "3 values with an empty or missing slice value were left out." in rule
    rule = notes(card_with_rows(row(), blank_values_left_out=1))[0]
    assert "1 value with an empty or missing slice value was left out." in rule
    assert "slice value" not in notes(card_with_rows(row()))[0]


def test_a3_a_bad_blank_count_makes_the_file_unreadable(tmp_path):
    from harness.monitor_file import UNREADABLE, read
    from tests.test_monitor_file import EXPECTED, plant_record
    for bad in (-1, True, 1.5, "2"):
        record = as_record(saved())
        record["blank_values_left_out"] = bad
        plant_record(tmp_path, record)
        assert read(tmp_path, EXPECTED).state == UNREADABLE, bad


def test_a3_the_saved_file_fields_include_the_blank_count():
    assert "blank_values_left_out" in monitor_shape.TOP_FIELDS
    assert Saved.__dataclass_fields__["blank_values_left_out"].default == 0
