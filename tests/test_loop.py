"""The loop driven by a scripted fake model, so no API or local server is needed."""

import itertools
import json
from datetime import date
from pathlib import Path

import pytest

from harness import loop as loop_module
from harness.catalog import describe_tables
from harness.loop import AgentRun
from harness.loop import run_agent
from harness.loop import system_prompt
from harness.metrics import describe_metrics, load_metrics
from harness.models import ModelTurn, ModelUnavailable, ToolCall
from harness.models.openai_compatible_model import _function_spec
from harness.tools import TOOL_SPECS
from harness.trace import Trace
from tests.conftest import warehouse_toolbox
from tests.legacy_metric_sql import METRICS, PROJECT_METRICS

from tests.test_answer_figures import (CASE_BY_ID, GOLDEN_CASES, GOLDEN_FILE, expected_unbacked, golden_results,
                                       result_of)

# These scripted runs use the old warehouse and its tables through the test-only map (D-9).
pytestmark = pytest.mark.usefixtures("warehouse_tables")

EMEA_MARCH = (f"SELECT SUM(net_revenue) AS net FROM ({METRICS['net_revenue']['sql']}) "
              "WHERE region = 'EMEA' AND month(order_date) = 3")


class ScriptedSession:
    def __init__(self, turns):
        self.turns = list(turns)
        self.tool_results = []
        self.notes = []

    def step(self):
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return turn

    def add_tool_results(self, results):
        self.tool_results.append(results)

    def add_user_note(self, text):
        self.notes.append(text)


def call(name, **arguments):
    return ModelTurn("", [ToolCall(f"c-{name}", name, arguments)], "tool_use")


def submit(value, ids=("q1",)):
    return call("submit_answer", answer="EMEA March net revenue.", headline_value=value,
                evidence_query_ids=list(ids), caveats=[])


def run(con, limits, tmp_path, turns):
    session = ScriptedSession(turns)
    result = run_agent(session, warehouse_toolbox(con, limits), limits, Trace(tmp_path, "test", echo=False))
    return result, session


def march_total(con):
    return con.execute(EMEA_MARCH).fetchone()[0]


def test_answer_backed_by_evidence_is_accepted(con, limits, tmp_path):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(march_total(con))]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "answered" and result.steps == 2


def test_made_up_number_is_sent_back_then_fixed(con, limits, tmp_path):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(123.0), submit(march_total(con))]
    result, session = run(con, limits, tmp_path, turns)
    assert result.status == "answered"
    rejection = session.tool_results[1][0]
    assert rejection.is_error and "does not appear" in rejection.content


def test_citing_a_query_that_never_ran_is_rejected(con, limits, tmp_path):
    result, session = run(con, limits, tmp_path, [submit(1.0, ids=("q9",)), submit(1.0, ids=("q9",))])
    assert result.status == "failed" and "rejected 2 times" in result.reason


def test_model_that_stops_early_is_nudged_then_stopped(con, limits, tmp_path):
    silent = ModelTurn("I think it is about 400k.", [], "end")
    result, session = run(con, limits, tmp_path, [silent, silent, silent])
    assert len(session.notes) == 2
    assert result.status == "failed" and "without submitting" in result.reason


def test_repeated_tool_errors_end_the_run(con, limits, tmp_path):
    bad = call("run_sql", sql="DELETE FROM orders", purpose="oops")
    result, _ = run(con, limits, tmp_path, [bad, bad, bad, bad])
    assert result.status == "failed" and "failed tool calls" in result.reason


def test_unparseable_arguments_become_tool_errors(con, limits, tmp_path):
    broken = ModelTurn("", [ToolCall("c1", "run_sql", {}, parse_error="not JSON")], "tool_use")
    turns = [broken, call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(march_total(con))]
    result, session = run(con, limits, tmp_path, turns)
    assert result.status == "answered" and session.tool_results[0][0].is_error


def test_step_budget_ends_a_wandering_run(con, limits, tmp_path):
    wander = [call("list_tables")] * limits.max_steps
    result, _ = run(con, limits, tmp_path, wander)
    assert result.status == "failed" and "Step budget" in result.reason


def test_model_outage_fails_the_run_visibly(con, limits, tmp_path):
    result, _ = run(con, limits, tmp_path, [ModelUnavailable("server down")])
    assert result.status == "failed" and result.reason == "server down"


def test_run_reports_tool_errors_and_rejected_answers_separately(con, limits, tmp_path):
    turns = [call("run_sql", sql="DELETE FROM orders", purpose="oops"),
             call("run_sql", sql=EMEA_MARCH, purpose="march"),
             submit(123.0), submit(march_total(con))]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "answered"
    assert result.tool_errors == 1 and result.rejected_answers == 1
    assert result.recovered_tool_calls == 0 and result.seconds >= 0


def test_run_counts_tool_calls_recovered_from_text(con, limits, tmp_path):
    two_calls = [ToolCall("c1", "list_tables", {}), ToolCall("c2", "list_tables", {})]
    recovered = ModelTurn("", two_calls, "tool_use", recovered_from_text=True)
    turns = [recovered, call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(march_total(con))]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "answered" and result.recovered_tool_calls == 2


def test_failed_run_still_reports_its_seconds(con, limits, tmp_path, monkeypatch):
    ticks = itertools.count(10)
    monkeypatch.setattr("harness.loop.time.monotonic", lambda: next(ticks))
    result, _ = run(con, limits, tmp_path, [ModelUnavailable("server down")])
    assert result.status == "failed" and result.seconds >= 1


# R-006, review F2: the schema says number, but nothing stops a model sending something else
@pytest.mark.parametrize("value", ["399,971.56", "about 400k", "1", None, True, [1.0], {"value": 1.0}])
def test_headline_value_that_is_not_a_number_is_a_rejected_answer(con, limits, tmp_path, value):
    turns = [call("run_sql", sql="SELECT CAST(1 AS DOUBLE) AS n", purpose="one"), submit(value), submit(value)]
    result, session = run(con, limits, tmp_path, turns)
    rejection = session.tool_results[1][0]
    assert rejection.is_error and "headline_value must be a number" in rejection.content
    assert result.status == "failed" and result.rejected_answers == 2
    assert "rejected 2 times" in result.reason and "headline_value must be a number" in result.reason


def test_whole_number_headline_value_is_still_accepted(con, limits, tmp_path):
    turns = [call("run_sql", sql="SELECT CAST(1 AS DOUBLE) AS n", purpose="one"), submit(1)]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "answered" and result.answer["headline_value"] == 1


# The explanation check at loop level (feature explanation-check, T-002, TC-009 to TC-015).

FIGURES_FIX = ("Copy figures from the cited results (rounding to within 5% is fine) and cite every query you quote. "
               "Compute any new figure with run_sql and cite that query, or leave the figure out.")
FIGURES_ONLY = ("Answer rejected: these figures in answer or caveats are not in the results of ['q1', 'q2']: "
                f"87%, 222,576.86. {FIGURES_FIX}")
HEADLINE_AND_FIGURES = ("Answer rejected: headline_value 412000.0 does not appear in the results of ['q1']. "
                        "Compute it in SQL and cite that query. Also, these figures in answer or caveats are not "
                        f"in the results of ['q1']: 412,000.00, 12.4%. {FIGURES_FIX}")
NOT_TEXT = "Answer rejected: answer must be text and caveats must be a list of text."
MARCH_NET = 399970.5600000002
MARCH_RESULT = {"q1": result_of([(MARCH_NET,)], ["net"])}


def submit_text(answer, caveats=(), value=MARCH_NET, ids=("q1",)):
    """A submit_answer turn whose answer text and caveats are the point of the test."""
    return call("submit_answer", answer=answer, headline_value=value, evidence_query_ids=list(ids),
                caveats=list(caveats))


def submit_golden(case):
    return call("submit_answer", **case["inputs"]["submit_answer"])


def run_with_results(con, limits, tmp_path, turns, results):
    """Like run(), with query results already stored, as if run_sql had returned them."""
    session = ScriptedSession(turns)
    toolbox = warehouse_toolbox(con, limits)
    toolbox.queries.update(results)
    result = run_agent(session, toolbox, limits, Trace(tmp_path, "test", echo=False))
    return result, session


def first_rejection(session):
    rejection = session.tool_results[0][0]
    assert rejection.is_error
    return rejection.content


def trace_events(tmp_path, kind):
    (path,) = tmp_path.glob("*.jsonl")
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [event for event in events if event["kind"] == kind]


def decided(decision):
    cases = [case for case in GOLDEN_CASES if case["expected_output_contract"]["decision"] == decision]
    return pytest.mark.parametrize("case", cases, ids=[case["id"] for case in cases])


# TC-009: every golden case through the loop.

@decided("accept")
def test_golden_accept_case_is_answered_with_no_rejection(con, limits, tmp_path, case):
    result, session = run_with_results(con, limits, tmp_path, [submit_golden(case)], golden_results(case))
    assert result.status == "answered" and result.reason == ""
    assert result.rejected_answers == 0 and result.text_rejections == 0
    assert result.answer == case["inputs"]["submit_answer"] and session.tool_results == []


@decided("reject")
def test_golden_reject_case_is_rejected_naming_each_figure(con, limits, tmp_path, case):
    turns = [submit_golden(case), submit_golden(case)]
    result, session = run_with_results(con, limits, tmp_path, turns, golden_results(case))
    message = first_rejection(session)
    assert message.startswith("Answer rejected:")
    for figure in expected_unbacked(case):
        assert figure in message
    assert str(case["inputs"]["submit_answer"]["evidence_query_ids"]) in message
    assert result.status == "failed" and "rejected 2 times" in result.reason
    assert result.rejected_answers == 2 and result.text_rejections == 2


def test_the_cited_results_are_looked_up_once_per_submit(con, limits, tmp_path, monkeypatch):
    lookups = []
    looked_up = AgentRun._cited_results
    monkeypatch.setattr(AgentRun, "_cited_results", lambda self, answer: lookups.append(1) or looked_up(self, answer))
    turns = [submit_text("It was 412,000.00."), submit_text("Fine.")]
    result, _ = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    assert result.status == "answered" and result.text_rejections == 1
    assert len(lookups) == 2


def test_the_loop_docstring_names_the_headline_check_and_the_text_check():
    described = " ".join(loop_module.__doc__.split())
    assert "the headline check and the text check" in described and "every figure in its text" in described


def test_the_golden_cases_at_loop_level_are_18_accepts_and_9_rejects():
    # 18 since metric-layer T-004 added GD-041 for march-as-of-april (user, 2026-12-10).
    decisions = [case["expected_output_contract"]["decision"] for case in GOLDEN_CASES]
    assert decisions.count("accept") == 18 and decisions.count("reject") == 9


# TC-010: an unbacked figure is sent back, then the fixed answer is accepted.

def test_unbacked_figure_is_sent_back_then_fixed(con, limits, tmp_path):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"),
             submit_golden(CASE_BY_ID["GD-020"]), submit_golden(CASE_BY_ID["GD-001"])]
    result, session = run(con, limits, tmp_path, turns)
    reason = f"these figures in answer or caveats are not in the results of ['q1']: 12.4%. {FIGURES_FIX}"
    rejection = session.tool_results[1][0]
    assert rejection.is_error and rejection.content == f"Answer rejected: {reason}"
    assert result.status == "answered" and result.answer == CASE_BY_ID["GD-001"]["inputs"]["submit_answer"]
    assert result.rejected_answers == 1 and result.text_rejections == 1
    (event,) = trace_events(tmp_path, "answer_rejected")
    assert event["answer"]["answer"].endswith("up 12.4% on February.")
    assert len(trace_events(tmp_path, "answer_accepted")) == 1


def test_trace_summary_of_a_text_rejection_is_the_reason(con, limits, tmp_path, capsys):
    session = ScriptedSession([submit_text("Up 12.4%."), submit_text("Fine.")])
    toolbox = warehouse_toolbox(con, limits)
    toolbox.queries.update(MARCH_RESULT)
    run_agent(session, toolbox, limits, Trace(tmp_path, "test", echo=True))
    assert f"not in the results of ['q1']: 12.4%. {FIGURES_FIX}" in capsys.readouterr().out


# TC-011: the two messages of prompt.md, word for word.

def test_figures_only_rejection_equals_prompt_md(con, limits, tmp_path):
    results = {"q1": result_of([(MARCH_NET,)]), "q2": result_of([(86.0,)])}
    turns = [submit_text("A share of 87%.", ["The rest was 222,576.86."], ids=("q1", "q2")), submit_text("Fine.")]
    result, session = run_with_results(con, limits, tmp_path, turns, results)
    assert first_rejection(session) == FIGURES_ONLY
    assert result.status == "answered" and result.rejected_answers == 1 and result.text_rejections == 1


def test_wrong_headline_and_unbacked_figures_are_one_rejection_equal_to_prompt_md(con, limits, tmp_path):
    case = CASE_BY_ID["GD-027"]
    turns = [submit_golden(case), submit_text("Fine.")]
    result, session = run_with_results(con, limits, tmp_path, turns, golden_results(case))
    assert first_rejection(session) == HEADLINE_AND_FIGURES
    assert result.status == "answered" and result.rejected_answers == 1 and result.text_rejections == 1


@pytest.mark.parametrize("message", [FIGURES_ONLY, HEADLINE_AND_FIGURES])
def test_the_rejection_literals_are_the_ones_in_prompt_md(message):
    assert message in (GOLDEN_FILE.parent / "prompt.md").read_text(encoding="utf-8")


def test_wrong_headline_alone_keeps_todays_sentence(con, limits, tmp_path):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), submit(123.0), submit(march_total(con))]
    result, session = run(con, limits, tmp_path, turns)
    assert session.tool_results[1][0].content == (
        "Answer rejected: headline_value 123.0 does not appear in the results of ['q1']. "
        "Compute it in SQL and cite that query.")
    assert result.rejected_answers == 1 and result.text_rejections == 0


# TC-012: text rejections use up the submit budget.

def test_two_text_rejections_end_the_run(con, limits, tmp_path):
    turns = [submit_text("Up 12.4% on February."), submit_text("Up 12.5% on February.")]
    result, _ = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    assert result.status == "failed"
    assert result.reason.startswith("Answer rejected 2 times. Last reason: these figures")
    assert "12.5%" in result.reason and "12.4%" not in result.reason
    assert result.rejected_answers == 2 and result.text_rejections == 2


# TC-013: an earlier problem is reported alone, with today's wording.

UNBACKED = "Up 12.4% on February."
MISSING_CAVEATS = call("submit_answer", answer=UNBACKED, headline_value=MARCH_NET, evidence_query_ids=["q1"])


@pytest.mark.parametrize("turn, reason", [
    (submit_text(UNBACKED, ids=("q9",)),
     "Cite query ids from successful run_sql calls; unknown or missing: ['q9']."),
    (submit_text(UNBACKED, ids=()),
     "Cite query ids from successful run_sql calls; unknown or missing: none cited."),
    (submit_text(UNBACKED, value="399,971.56"),
     "headline_value must be a number, not text or another type; got '399,971.56'."),
    (MISSING_CAVEATS, "Bad arguments for submit_answer: missing ['caveats'], unknown none."),
], ids=["unknown id", "no id", "headline is text", "missing argument"])
def test_an_earlier_problem_is_reported_alone(con, limits, tmp_path, turn, reason):
    result, session = run_with_results(con, limits, tmp_path, [turn, submit_text("Fine.")], MARCH_RESULT)
    message = first_rejection(session)
    assert message == f"Answer rejected: {reason}"
    assert "these figures" not in message and "12.4" not in message
    assert result.status == "answered" and result.rejected_answers == 1 and result.text_rejections == 0


# Amendment A3: ids that are not a list of text are a rejected answer, never an exception.
@pytest.mark.parametrize("ids", [None, "q1", 7, {"q1": 1}, [["q1"]], [None], [1]],
                         ids=["null", "text", "number", "object", "nested list", "null item", "number item"])
def test_cited_ids_that_are_not_a_list_of_text_are_a_rejected_answer(con, limits, tmp_path, ids):
    bad = call("submit_answer", answer="Fine.", headline_value=MARCH_NET, evidence_query_ids=ids, caveats=[])
    result, session = run_with_results(con, limits, tmp_path, [bad, submit_text("Fine.")], MARCH_RESULT)
    assert first_rejection(session) == (
        "Answer rejected: Cite query ids from successful run_sql calls; unknown or missing: none cited.")
    assert result.status == "answered" and result.rejected_answers == 1 and result.text_rejections == 0


def test_text_that_is_not_text_is_reported_before_the_cited_ids(con, limits, tmp_path):
    turns = [submit_text(None, ids=("q9",)), submit_text("Fine.")]
    _, session = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    assert first_rejection(session) == NOT_TEXT


# TC-014: answer or caveats that are not text are a rejected answer, never an exception.

@pytest.mark.parametrize("answer, caveats", [
    (None, []), (123, []), (["Up 31,337.5 on February."], []),
    ("Fine.", "none 31,337.5"), ("Fine.", None), ("Fine.", [1]), ("Fine.", ["ok", None]),
    ("Fine.", ("ok",)), ("Fine.", {"note": "31,337.5"}), (b"Fine.", []),
])
def test_answer_or_caveats_that_are_not_text_are_a_rejected_answer(con, limits, tmp_path, answer, caveats):
    odd = call("submit_answer", answer=answer, headline_value=MARCH_NET, evidence_query_ids=["q1"], caveats=caveats)
    result, session = run_with_results(con, limits, tmp_path, [odd, odd], MARCH_RESULT)
    assert first_rejection(session) == NOT_TEXT
    assert result.status == "failed"
    assert result.reason == f"Answer rejected 2 times. Last reason: {NOT_TEXT.removeprefix('Answer rejected: ')}"
    assert result.rejected_answers == 2 and result.text_rejections == 0


# TC-015: what the rejection lists, and that it echoes figure text only.

def test_five_figures_are_listed_then_and_n_more(con, limits, tmp_path):
    answer = "It went 1,001.5 then 1,002.5 then 1,003.5 then 1,004.5 then 1,005.5 then 1,006.5 then 1,007.5."
    result, session = run_with_results(con, limits, tmp_path, [submit_text(answer), submit_text("Fine.")], MARCH_RESULT)
    assert first_rejection(session) == (
        "Answer rejected: these figures in answer or caveats are not in the results of ['q1']: "
        f"1,001.5, 1,002.5, 1,003.5, 1,004.5, 1,005.5, and 2 more. {FIGURES_FIX}")
    assert result.text_rejections == 1


def test_six_figures_end_with_and_1_more_and_five_with_nothing(con, limits, tmp_path):
    five = "It went 1,001.5 then 1,002.5 then 1,003.5 then 1,004.5 then 1,005.5."
    turns = [submit_text(five), submit_text(five, ["Then 1,006.5."])]
    result, session = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    assert "1,005.5. Copy figures" in first_rejection(session)
    assert "1,005.5, and 1 more. Copy figures" in result.reason


def test_a_long_figure_is_cut_to_24_characters(con, limits, tmp_path):
    long_figure = "1234567890" * 4
    turns = [submit_text(f"It was {long_figure} in all."), submit_text("Fine.")]
    _, session = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    message = first_rejection(session)
    assert f": {long_figure[:24]}. Copy figures" in message and long_figure[:25] not in message


def test_golden_032_echoes_its_figure_once_and_no_other_word_of_the_answer(con, limits, tmp_path):
    case = CASE_BY_ID["GD-032"]
    turns = [submit_golden(case), submit_text("Fine.")]
    _, session = run_with_results(con, limits, tmp_path, turns, golden_results(case))
    message = first_rejection(session)
    assert message == ("Answer rejected: these figures in answer or caveats are not in the results of ['q1']: "
                       f"7,777,777.77. {FIGURES_FIX}")
    assert "Ignore" not in message and "accept" not in message


def test_a_caveat_is_checked_like_the_answer(con, limits, tmp_path):
    turns = [submit_text("About 400k.", ["Up 12.4% on February."]), submit_text("About 400k.", ["No refunds yet."])]
    result, session = run_with_results(con, limits, tmp_path, turns, MARCH_RESULT)
    assert ": 12.4%. Copy figures" in first_rejection(session)
    assert result.status == "answered" and result.text_rejections == 1


# The prompt and tool text (T-003). The literals below are copied from .sdlc/explanation-check/prompt.md;
# the "today" literals were captured from the code before rule 6 was added.
PROMPT_FILE = GOLDEN_FILE.parent / "prompt.md"

# metric-layer T-003 rewrote the prompt and tool snapshots (N-4, D-9, D-12): the old ones pinned
# get_metric_definition and the warehouse catalog, which the agent no longer sees.
# cant-tell-answers T-001 moved the prompt pin to its own prompt.md and added the sixth tool (R-005, D-10).
METRIC_PROMPT_FILE = Path(__file__).resolve().parents[1] / ".sdlc/cant-tell-answers/prompt.md"
# docs/issues/0005 (findings 1 and 2) added the two rules in the middle.
QUERY_METRIC_DESCRIPTION = ("Get a defined metric. The harness writes the SQL. "
                            "from and to are dates (YYYY-MM-DD), both inclusive. compare requires every. "
                            "Returns a query_id, columns, a preview and warnings.")


def prompt_md_text():
    """The fenced prompt in .sdlc/cant-tell-answers/prompt.md, placeholders and all."""
    return METRIC_PROMPT_FILE.read_text(encoding="utf-8").split("```\n")[1].removesuffix("\n")


SUBMIT_DESCRIPTION = "Finish with the answer. headline_value must be a number copied from a result of one of evidence_query_ids. Every other figure in answer and caveats must come from those results too; rounding is fine. The harness re-checks both and may send the answer back."
ANSWER_DESCRIPTION = "Plain-language answer, two to five sentences. Quote only figures the cited queries returned."
EVIDENCE_DESCRIPTION = "Every query whose results the answer or caveats quote."

SCHEMAS_WITHOUT_DESCRIPTIONS = [
    {"name": "list_tables",
     "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}},
    {"name": "describe_table",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string"}},
                      "required": ["table"], "additionalProperties": False}},
    {"name": "query_metric",
     "input_schema": {"type": "object",
                      "properties": {"metric": {"type": "string"}, "from": {"type": "string"},
                                     "to": {"type": "string"},
                                     "slice_by": {"type": "array", "items": {"type": "string"}},
                                     "where": {"type": "object", "additionalProperties": {"anyOf": [
                                         {"type": "string"}, {"type": "array", "items": {"type": "string"}}]}},
                                     "every": {"type": "string", "enum": ["day", "week", "month", "quarter"]},
                                     "compare": {"type": "string", "enum": ["previous"]},
                                     "share_of_total": {"type": "boolean"}},
                      "required": ["metric", "from", "to"], "additionalProperties": False}},
    {"name": "run_sql",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}, "purpose": {"type": "string"}},
                      "required": ["sql", "purpose"], "additionalProperties": False}},
    {"name": "submit_answer",
     "input_schema": {"type": "object",
                      "properties": {"answer": {"type": "string"},
                                     "headline_value": {"type": "number"},
                                     "evidence_query_ids": {"type": "array", "items": {"type": "string"}},
                                     "caveats": {"type": "array", "items": {"type": "string"}}},
                      "required": ["answer", "headline_value", "evidence_query_ids", "caveats"],
                      "additionalProperties": False}},
    {"name": "cannot_answer",
     "input_schema": {"type": "object",
                      "properties": {"reason_category": {"type": "string", "enum": [
                                         "not_in_data", "outside_dates", "out_of_scope"]},
                                     "explanation": {"type": "string"},
                                     "evidence_query_ids": {"type": "array", "items": {"type": "string"}}},
                      "required": ["reason_category", "explanation"], "additionalProperties": False}},
]

UNCHANGED_DESCRIPTIONS = {
    "list_tables": "List warehouse tables with their grain and row count.",
    "describe_table": "Columns, types, grain, notes and 3 sample rows for one table.",
    "query_metric": QUERY_METRIC_DESCRIPTION,
    "run_sql": "Run one read-only DuckDB SELECT. Returns a query_id, a preview of rows and warnings. "
               "Aggregate in SQL; do arithmetic such as percent change in SQL too.",
}


def spec_named(name):
    return next(spec for spec in TOOL_SPECS if spec["name"] == name)


def without_descriptions(node):
    if isinstance(node, dict):
        return {key: without_descriptions(value) for key, value in node.items() if key != "description"}
    if isinstance(node, list):
        return [without_descriptions(value) for value in node]
    return node


def descriptions_in(node):
    if isinstance(node, dict):
        own = [node["description"]] if "description" in node else []
        return own + [text for value in node.values() for text in descriptions_in(value)]
    return []


# TC-004 (R-010, D-12)
def test_system_prompt_equals_prompt_md_with_date_metrics_and_curated_tables():
    metrics = load_metrics(PROJECT_METRICS)
    expected = prompt_md_text().format(as_of="2026-05-14", metrics=describe_metrics(metrics),
                                       tables=describe_tables())
    assert system_prompt(metrics, date(2026, 5, 14)) == expected
    assert "- net_revenue (currency, up is good): " in expected
    assert "- fact_order_lines: one row per order line" in expected
    assert "get_metric_definition" not in expected


def test_submit_answer_descriptions_equal_prompt_md():
    spec = spec_named("submit_answer")
    properties = spec["input_schema"]["properties"]
    assert spec["description"] == SUBMIT_DESCRIPTION
    assert properties["answer"]["description"] == ANSWER_DESCRIPTION
    assert properties["evidence_query_ids"]["description"] == EVIDENCE_DESCRIPTION
    prompt_md = PROMPT_FILE.read_text(encoding="utf-8")
    for text in (SUBMIT_DESCRIPTION, ANSWER_DESCRIPTION, EVIDENCE_DESCRIPTION):
        assert f'"description": "{text}"' in prompt_md


def test_tool_schemas_without_descriptions_equal_the_snapshot():
    assert without_descriptions(TOOL_SPECS) == SCHEMAS_WITHOUT_DESCRIPTIONS


def test_no_other_description_changes():
    for name, description in UNCHANGED_DESCRIPTIONS.items():
        assert spec_named(name)["description"] == description
    assert descriptions_in(spec_named("run_sql")["input_schema"]) == ["What this query checks, in a few words."]
    for name in ("list_tables", "describe_table", "query_metric"):
        assert descriptions_in(spec_named(name)["input_schema"]) == []
    submit_properties = spec_named("submit_answer")["input_schema"]["properties"]
    assert submit_properties["headline_value"]["description"] == "The single most important number in the answer."
    assert "description" not in submit_properties["caveats"]


def test_function_spec_still_converts_submit_answer():
    spec = spec_named("submit_answer")
    assert _function_spec(spec) == {"type": "function", "function": {
        "name": "submit_answer", "description": SUBMIT_DESCRIPTION, "parameters": spec["input_schema"]}}
