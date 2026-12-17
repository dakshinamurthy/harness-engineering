"""The four sample-run tickets (docs/issues/0002 to 0005, GitHub issues 7 to 10), fixed on fix/sample-run-issues.

0002: an unknown `where` value is refused with the valid values. 0003: a request after the last arrival day
says so; one that straddles it is warned. 0004 and 0005: the prompt and tool text, and comparison nulls.
"""

import json
import tomllib
from datetime import date
from pathlib import Path

import pytest

from harness import checks, metric_data
from harness.config import Limits
from harness.loop import system_prompt
from harness.metric_query import SLICES, check_request, run_metric
from harness.metrics import load_metrics
from harness.sql_runner import QueryRejected, QueryResult, connect
from harness.tools import TOOL_SPECS, Toolbox

ROOT = Path(__file__).resolve().parents[1]
METRICS = load_metrics(ROOT / "metrics.toml")
MAY_14 = date(2026, 5, 14)
MARCH = {"from": "2026-03-01", "to": "2026-03-31"}
SPELLING_HINT = "value spellings"

SLICE_VALUES = {
    "region": "AMER, APAC, EMEA",
    "country": "AU, BR, CA, DE, ES, FR, GB, JP, US",
    "segment": "business, consumer",
    "channel": "online, retail, wholesale",
    "category": "garden, kitchen, office, outdoor",
}


@pytest.fixture
def lake(curated_lake):
    connection = connect(curated_lake[MAY_14])
    yield connection
    connection.close()


@pytest.fixture
def toolbox(lake, limits):
    return Toolbox(lake, limits, METRICS, MAY_14)


def refusal(lake, request: dict) -> str:
    assert check_request(request, METRICS, MAY_14) == ""
    with pytest.raises(QueryRejected) as caught:
        run_metric(lake, request, METRICS, MAY_14, Limits())
    assert "\n" not in str(caught.value)
    return str(caught.value)


def spec_named(name: str) -> dict:
    return next(spec for spec in TOOL_SPECS if spec["name"] == name)


# 0002 (issue 7)

@pytest.mark.parametrize("slice_", list(SLICE_VALUES))
def test_an_unknown_value_for_each_slice_is_refused_with_the_valid_values(lake, slice_):
    request = {"metric": "units_sold", "where": {slice_: "Americas"}, **MARCH}
    assert refusal(lake, request) == f"{slice_} has no value 'Americas'. Values: {SLICE_VALUES[slice_]}."


def test_the_ticket_request_is_refused_as_the_ticket_words_it(lake):
    request = {"metric": "net_revenue", "where": {"region": "Americas"}, **MARCH}
    assert refusal(lake, request) == "region has no value 'Americas'. Values: AMER, APAC, EMEA."


def test_a_list_with_one_unknown_member_is_refused_and_names_that_member(lake):
    request = {"metric": "net_revenue", "where": {"country": ["DE", "Germany", "FR"]}, **MARCH}
    assert refusal(lake, request) == f"country has no value 'Germany'. Values: {SLICE_VALUES['country']}."


def test_every_where_key_is_checked_not_only_the_first(lake):
    request = {"metric": "net_revenue", "where": {"region": "EMEA", "channel": "web"}, **MARCH}
    assert refusal(lake, request) == "channel has no value 'web'. Values: online, retail, wholesale."


def test_a_ratio_metric_checks_values_too(lake):
    request = {"metric": "refund_rate", "where": {"region": "Europe"}, **MARCH}
    assert refusal(lake, request) == "region has no value 'Europe'. Values: AMER, APAC, EMEA."


def test_a_long_unknown_value_is_cut_short(lake):
    message = refusal(lake, {"metric": "net_revenue", "where": {"region": "x" * 500}, **MARCH})
    assert message.endswith("... Values: AMER, APAC, EMEA.") and len(message) < 120


def test_a_slice_with_many_values_lists_the_first_twenty_and_counts_the_rest():
    import duckdb
    con = duckdb.connect()
    con.execute("CREATE TABLE dim_customer AS SELECT printf('C%02d', i) AS country FROM range(1, 26) AS t(i)")
    problem = metric_data.value_problem(con, {"country": "ZZ"})
    listed = ", ".join(f"C{number:02d}" for number in range(1, 21))
    assert problem == f"country has no value 'ZZ'. Values: {listed} and 5 more."
    assert metric_data.value_problem(con, {"country": ["C25", "C01"]}) == ""


def test_known_values_run_as_before(lake):
    request = {"metric": "net_revenue", "where": {"region": "EMEA", "country": ["DE", "FR"]}, **MARCH}
    assert len(run_metric(lake, request, METRICS, MAY_14, Limits()).rows) == 1


def test_each_slice_has_a_view_that_lists_its_values():
    assert set(metric_data.VALUE_VIEWS) == set(SLICES)


def test_the_tool_reports_an_unknown_value_as_one_error_line(toolbox):
    outcome = toolbox.call("query_metric", {"metric": "net_revenue", "where": {"region": "Americas"}, **MARCH})
    assert outcome.is_error and outcome.content == "region has no value 'Americas'. Values: AMER, APAC, EMEA."
    assert toolbox.queries == {}


def test_every_golden_expected_request_still_runs_unchanged(curated_lake):
    questions = tomllib.loads((ROOT / "evals/golden.toml").read_text(encoding="utf-8"))["question"]
    expected = [question for question in questions if "expected" in question]
    assert len(expected) == 6
    for question in expected:
        as_of = date.fromisoformat(question["as_of"])
        request = {key: value for key, value in question["expected"].items() if key != "pick"}
        con = connect(curated_lake[as_of])
        try:
            result = run_metric(con, request, METRICS, as_of, Limits())
        finally:
            con.close()
        assert result.rows and result.warnings == [], question["id"]


# 0003 (issue 8)

def test_a_request_wholly_after_the_last_arrival_day_says_so_and_gives_no_spelling_hint(lake):
    request = {"metric": "net_revenue", "where": {"region": "EMEA"}, "from": "2026-05-01", "to": "2026-05-14"}
    message = refusal(lake, request)
    assert message == "No orders have arrived after 2026-04-30; the request starts on 2026-05-01."
    assert SPELLING_HINT not in message


def test_a_line_metric_names_its_own_source_table(lake):
    request = {"metric": "units_sold", "from": "2026-05-02", "to": "2026-05-10"}
    assert refusal(lake, request) == "No order lines have arrived after 2026-04-30; the request starts on 2026-05-02."


def test_a_ratio_after_the_last_arrival_day_is_refused_too(lake):
    request = {"metric": "refund_rate", "from": "2026-05-01", "to": "2026-05-14"}
    assert refusal(lake, request) == "No orders have arrived after 2026-04-30; the request starts on 2026-05-01."


def test_the_tool_reports_the_late_request_as_an_error_with_no_warning(toolbox):
    outcome = toolbox.call("query_metric", {"metric": "net_revenue", "from": "2026-05-01", "to": "2026-05-14"})
    assert outcome.is_error and outcome.warnings == ()
    assert outcome.content == "No orders have arrived after 2026-04-30; the request starts on 2026-05-01."


def test_a_misspelled_value_in_a_late_period_still_gets_the_message_about_the_value(lake):
    request = {"metric": "net_revenue", "where": {"region": "Emea"}, "from": "2026-05-01", "to": "2026-05-14"}
    assert refusal(lake, request) == "region has no value 'Emea'. Values: AMER, APAC, EMEA."


def test_a_request_that_straddles_the_last_arrival_day_returns_its_rows_and_says_it_is_incomplete(toolbox, lake):
    straddling = {"metric": "net_revenue", "where": {"region": "EMEA"}, "from": "2026-04-01", "to": "2026-05-14"}
    outcome = toolbox.call("query_metric", straddling)
    body = json.loads(outcome.content)
    april = run_metric(lake, {**straddling, "to": "2026-04-30"}, METRICS, MAY_14, Limits())
    assert not outcome.is_error and body["row_count"] == 1
    assert body["preview"] == [[round(float(april.rows[0][0]), 2)]]
    assert body["warnings"] == ["No orders have arrived after 2026-04-30; the period to 2026-05-14 is incomplete."]
    assert outcome.warnings == tuple(body["warnings"])


def test_a_request_that_ends_on_the_last_arrival_day_has_no_warning(toolbox):
    body = json.loads(toolbox.call("query_metric", {"metric": "net_revenue", "from": "2026-04-01",
                                                    "to": "2026-04-30"}).content)
    assert body["warnings"] == []


# 0004 (issue 9)

STEP_7 = ("7. If the data cannot answer the question (it is not in these tables; it is about dates outside the data, "
          "which includes dates for which no data has arrived yet; or it is not a question about this business's "
          "data), call cannot_answer and say why. Never report 0 or an estimate in place of missing data.")
CANNOT_ANSWER_DESCRIPTION = (
    "Finish when the data cannot answer the question. reason_category is not_in_data, outside_dates (dates before "
    "the data starts, after the as-of date, or for which no data has arrived yet) or out_of_scope. explanation is "
    "one or two plain sentences; quote only figures a cited query returned.")


def test_the_prompt_says_outside_dates_covers_dates_with_no_data_yet():
    assert STEP_7 in system_prompt(METRICS, MAY_14).splitlines()


def test_the_cannot_answer_text_says_outside_dates_covers_dates_with_no_data_yet():
    spec = spec_named("cannot_answer")
    assert spec["description"] == CANNOT_ANSWER_DESCRIPTION
    assert spec["input_schema"]["properties"]["reason_category"]["enum"] == [
        "not_in_data", "outside_dates", "out_of_scope"]


# 0005 (issue 10)

QUERY_METRIC_DESCRIPTION = ("Get a defined metric. The harness writes the SQL. from and to are dates (YYYY-MM-DD), "
                            "both inclusive. compare requires every. Returns a query_id, columns, a preview and "
                            "warnings.")
STEP_8 = "8. Amounts are in the data's single currency. Report figures without a currency symbol."


def test_compare_without_every_is_still_refused_and_the_tool_text_names_the_rule():
    request = {"metric": "net_revenue", "compare": "previous", **MARCH}
    assert check_request(request, METRICS, MAY_14) == "compare needs every (one of day, week, month, quarter)."
    assert "compare requires every." in spec_named("query_metric")["description"]


def test_the_query_metric_text_says_from_and_to_are_inclusive():
    assert spec_named("query_metric")["description"] == QUERY_METRIC_DESCRIPTION


def test_the_prompt_says_to_report_amounts_without_a_currency_symbol():
    prompt = system_prompt(METRICS, MAY_14)
    assert STEP_8 in prompt.splitlines()
    assert prompt.index(STEP_7) < prompt.index(STEP_8) < prompt.index("\n\nMetrics:\n")


def test_the_first_period_of_a_comparison_has_no_null_warning(toolbox):
    quarters = {"metric": "net_revenue", "from": "2026-01-01", "to": "2026-03-31", "every": "month",
                "compare": "previous"}
    body = json.loads(toolbox.call("query_metric", quarters).content)
    assert body["preview"][0][2:] == [None, None, None]
    assert body["warnings"] == []


def compared(rows: list) -> QueryResult:
    return QueryResult("", ["period", "value", "previous_value", "change", "percent_change"], rows, False, 0.0)


def test_a_null_in_value_still_warns_and_so_does_a_null_beside_a_previous_value():
    result = compared([(date(2026, 1, 1), None, None, None, None),
                       (date(2026, 2, 1), 5.0, 0.0, 5.0, None),
                       (date(2026, 3, 1), 6.0, 5.0, 1.0, 20.0)])
    assert checks.check_metric_result(result) == [
        "Column 'value' has 1 null value(s) out of 3.",
        "Column 'percent_change' has 1 null value(s) out of 3."]


def test_run_sql_results_keep_every_null_warning():
    result = compared([(date(2026, 1, 1), 1.0, None, None, None)])
    assert len(checks.check_result(result)) == 3


def test_a_metric_result_without_compare_is_checked_as_any_result():
    result = QueryResult("", ["value"], [], False, 0.0)
    assert checks.check_metric_result(result) == checks.check_result(result)
