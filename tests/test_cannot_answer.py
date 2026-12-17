"""cannot_answer at the tool and loop seams (feature cant-tell-answers, T-001). Scripted model, offline."""

import dataclasses
from pathlib import Path

import pytest

from harness import loop as loop_module
from harness import tools
from harness.loop import AgentRun, run_agent
from harness.models import ModelTurn
from harness.trace import Trace
from tests.conftest import warehouse_toolbox
from tests.test_agent_as_of import project, run_command
from tests.test_answer_figures import result_of
from tests.test_loop import EMEA_MARCH, ScriptedSession, call, march_total, submit, trace_events

pytestmark = pytest.mark.usefixtures("warehouse_tables")

PROMPT_MD = (Path(__file__).resolve().parents[1] / ".sdlc/cant-tell-answers/prompt.md").read_text(encoding="utf-8")

# The literals below are copied from .sdlc/cant-tell-answers/prompt.md and the design's tool contract.
FORM = ("cannot_answer needs reason_category (one of not_in_data, outside_dates, out_of_scope) and explanation "
        "(one or two plain sentences, as text); evidence_query_ids is optional.")
UNKNOWN_Q9 = ("evidence_query_ids names queries that did not run: ['q9']. "
              "Cite ids of successful queries, or leave it out.")
FIGURE_412 = ("these figures in explanation are not in the results of ['q1']: 412,000. "
              "Quote only figures a cited query returned, or leave the figure out.")
ALREADY = "An answer was already accepted."
ACCEPTED = "Answer accepted."
NUDGE = ("You stopped without finishing. Continue with tools, or finish with submit_answer (with your evidence) "
         "or cannot_answer.")
UNKNOWN_TOOL = "Unknown tool 'nope'. Tools: list_tables, describe_table, query_metric, run_sql, submit_answer, cannot_answer."
NO_COST = "There is no cost data, so profit cannot be worked out."
SIXTH_SPEC = {
    "name": "cannot_answer",
    # docs/issues/0004 reworded outside_dates.
    "description": "Finish when the data cannot answer the question. reason_category is not_in_data, outside_dates "
                   "(dates before the data starts, after the as-of date, or for which no data has arrived yet) or "
                   "out_of_scope. explanation is one or two plain sentences; quote only figures a cited query "
                   "returned.",
    "input_schema": {
        "type": "object",
        "properties": {
            "reason_category": {"type": "string", "enum": ["not_in_data", "outside_dates", "out_of_scope"]},
            "explanation": {"type": "string", "description": "One or two plain sentences saying why. "
                                                             "Quote only figures a cited query returned."},
            "evidence_query_ids": {"type": "array", "items": {"type": "string"},
                                   "description": "Optional: queries that show the gap."}},
        "required": ["reason_category", "explanation"], "additionalProperties": False}}

GOOD = {"reason_category": "not_in_data", "explanation": NO_COST}
# TC-001: problems of form a careless model makes.
BAD_FORM = {
    "no category": {"explanation": NO_COST},
    "no explanation": {"reason_category": "not_in_data"},
    "extra key": {**GOOD, "headline_value": 0},
    "unlisted category": {**GOOD, "reason_category": "too_hard"},
    "blank explanation": {**GOOD, "explanation": "  \n"},
}
# TC-SEC-03 (security F-3): any JSON type can arrive in any field.
BAD_TYPES = {
    "category list": {**GOOD, "reason_category": ["not_in_data"]},
    "category object": {**GOOD, "reason_category": {"is": "not_in_data"}},
    "category number": {**GOOD, "reason_category": 1},
    "category null": {**GOOD, "reason_category": None},
    "category true": {**GOOD, "reason_category": True},
    "explanation list": {**GOOD, "explanation": [NO_COST]},
    "explanation object": {**GOOD, "explanation": {"text": NO_COST}},
    "explanation number": {**GOOD, "explanation": 412000},
    "explanation blank": {**GOOD, "explanation": ""},
    "ids text": {**GOOD, "evidence_query_ids": "q1"},
    "ids holding a list": {**GOOD, "evidence_query_ids": [["q1"]]},
    "ids holding a number": {**GOOD, "evidence_query_ids": [1]},
    "ids null": {**GOOD, "evidence_query_ids": None},
    "extra key": {**GOOD, "caveats": []},
}


def by_name(cases):
    return pytest.mark.parametrize("arguments", list(cases.values()), ids=list(cases))


def decline(category="not_in_data", explanation=NO_COST, **more):
    return call("cannot_answer", reason_category=category, explanation=explanation, **more)


def one_turn(*turns):
    """One model turn holding the calls of several single-call turns, in order."""
    return ModelTurn("", [turn.tool_calls[0] for turn in turns], "tool_use")


def allowing(limits, attempts):
    return dataclasses.replace(limits, max_submit_attempts=attempts)


@pytest.fixture
def replies(monkeypatch):
    """Every tool result the loop made, in order: the last turn's results never reach the session."""
    seen = []
    handle = AgentRun._handle

    def recording(self, tool_call):
        seen.append(handle(self, tool_call))
        return seen[-1]

    monkeypatch.setattr(AgentRun, "_handle", recording)
    return seen


def run(con, limits, tmp_path, turns, results=None):
    session = ScriptedSession(turns)
    toolbox = warehouse_toolbox(con, limits)
    toolbox.queries.update(results or {})
    return run_agent(session, toolbox, limits, Trace(tmp_path, "test", echo=False)), session


def rejections(replies):
    return [reply.content for reply in replies if reply.is_error]


# TC-001 (R-002, D-3)
@pytest.mark.parametrize("arguments", [GOOD, {**GOOD, "evidence_query_ids": []},
                                       {**GOOD, "reason_category": "outside_dates", "evidence_query_ids": ["q1"]},
                                       {**GOOD, "reason_category": "out_of_scope"}])
def test_a_well_formed_call_has_no_problem_of_form(arguments):
    assert tools.cannot_answer_problem(arguments) == ""


@by_name(BAD_FORM)
def test_any_problem_of_form_gives_the_one_line_of_prompt_md(arguments):
    assert tools.cannot_answer_problem(arguments) == FORM
    assert FORM in PROMPT_MD


# TC-SEC-03, GD-115 (security F-3)
@by_name({**BAD_TYPES, "arguments a list": [GOOD], "arguments null": None})
def test_a_wrong_type_gives_the_form_line_and_raises_nothing(arguments):
    assert tools.cannot_answer_problem(arguments) == FORM


@by_name(BAD_TYPES)
def test_a_wrong_type_is_one_rejected_answer_and_the_run_goes_on(con, limits, tmp_path, replies, arguments):
    result, _ = run(con, limits, tmp_path, [call("cannot_answer", **arguments), decline()])
    assert rejections(replies) == [f"Answer rejected: {FORM}"]
    assert result.status == "cannot_answer" and result.rejected_answers == 1 and result.text_rejections == 0


# TC-004 (R-001, D-2); the five other tools are pinned by the snapshot in tests/test_loop.py.
def test_the_sixth_tool_is_cannot_answer_as_designed():
    assert [spec["name"] for spec in tools.TOOL_SPECS] == [
        "list_tables", "describe_table", "query_metric", "run_sql", "submit_answer", "cannot_answer"]
    assert tools.TOOL_SPECS[5] == SIXTH_SPEC
    assert tools.CANNOT_ANSWER == "cannot_answer"
    assert tools.REASON_CATEGORIES == ("not_in_data", "outside_dates", "out_of_scope")
    for text in (SIXTH_SPEC["description"], "One or two plain sentences saying why. Quote only figures a cited "
                 "query returned.", "Optional: queries that show the gap."):
        assert f'"{text}"' in PROMPT_MD


# TC-010 (R-001, D-1, D-8)
def test_a_well_formed_cannot_answer_ends_the_run(con, limits, tmp_path, replies):
    result, session = run(con, limits, tmp_path, [call("list_tables"), decline(), call("list_tables")])
    assert result.status == "cannot_answer" and result.reason == ""
    assert result.answer == GOOD
    assert result.steps == 2 and len(session.turns) == 1
    assert replies[-1].content == ACCEPTED and not replies[-1].is_error
    assert result.rejected_answers == 0 and result.tool_errors == 0
    (accepted,) = trace_events(tmp_path, "cannot_answer_accepted")
    assert accepted["reason_category"] == "not_in_data" and accepted["as_of"] == "2026-04-30"
    assert accepted["answer"] == GOOD
    assert trace_events(tmp_path, "run_end")[0]["status"] == "cannot_answer"
    assert trace_events(tmp_path, "answer_accepted") == []


# TC-011, GD-105 (R-002, D-3, D-6)
def test_an_unlisted_category_is_sent_back_naming_the_three(con, limits, tmp_path, replies):
    result, session = run(con, limits, tmp_path, [decline("too_hard"), decline("outside_dates")])
    assert session.tool_results[0][0].content == f"Answer rejected: {FORM}"
    assert session.tool_results[0][0].is_error
    assert result.status == "cannot_answer" and result.answer["reason_category"] == "outside_dates"
    assert result.rejected_answers == 1 and result.text_rejections == 0 and result.tool_errors == 0
    assert len(trace_events(tmp_path, "answer_rejected")) == 1


# TC-012, GD-109 (D-4)
def test_citing_a_query_that_did_not_run_is_sent_back_naming_it(con, limits, tmp_path, replies):
    result, _ = run(con, limits, tmp_path, [decline(evidence_query_ids=["q9"]), decline()])
    assert rejections(replies) == [f"Answer rejected: {UNKNOWN_Q9}"]
    assert result.status == "cannot_answer" and result.rejected_answers == 1 and result.text_rejections == 0


@pytest.mark.parametrize("more", [{}, {"evidence_query_ids": []}, {"evidence_query_ids": ["q1"]}])
def test_query_ids_are_optional_and_a_real_one_is_accepted(con, limits, tmp_path, more):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), decline(**more)]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "cannot_answer" and result.rejected_answers == 0
    assert result.answer == {**GOOD, **more}


# TC-013, GD-106, GD-107 (R-003, D-5, O-2)
def test_a_figure_no_cited_query_returned_is_sent_back_naming_it(con, limits, tmp_path, replies):
    quoting = "Revenue was 412,000 but cost is missing."
    turns = [decline(explanation=quoting, evidence_query_ids=["q1"]), decline()]
    result, _ = run(con, limits, tmp_path, turns, {"q1": result_of([(1.5,)])})
    assert rejections(replies) == [f"Answer rejected: {FIGURE_412}"]
    assert result.status == "cannot_answer" and result.rejected_answers == 1 and result.text_rejections == 1


def test_a_figure_with_no_citation_is_sent_back(con, limits, tmp_path, replies):
    result, _ = run(con, limits, tmp_path, [decline(explanation="Revenue was 412,000 but cost is missing."), decline()])
    assert rejections(replies) == [f"Answer rejected: {FIGURE_412.replace("['q1']", '[]')}"]
    assert result.text_rejections == 1


def test_a_figure_a_cited_query_returned_is_accepted(con, limits, tmp_path):
    turns = [decline(explanation="Revenue was 412,000 but cost is missing.", evidence_query_ids=["q1"])]
    result, _ = run(con, limits, tmp_path, turns, {"q1": result_of([(412000.0,)])})
    assert result.status == "cannot_answer" and result.rejected_answers == 0


@pytest.mark.parametrize("explanation", [
    "The data starts on 2026-01-01.",
    "There is no data for December 2025; the data starts in January 2026.",
    "Q4 2025 is before the data."])
def test_dates_and_years_in_the_explanation_are_accepted(con, limits, tmp_path, explanation):
    result, _ = run(con, limits, tmp_path, [decline("outside_dates", explanation)])
    assert result.status == "cannot_answer" and result.rejected_answers == 0


def test_the_figures_line_names_at_most_five_figures(con, limits, tmp_path, replies):
    many = "Counts were 1,101 then 2,202 then 3,303 then 4,404 then 5,505 then 6,606 then 7,707."
    run(con, limits, tmp_path, [decline(explanation=many), decline()])
    assert rejections(replies) == [
        "Answer rejected: these figures in explanation are not in the results of []: 1,101, 2,202, 3,303, 4,404, "
        "5,505, and 2 more. Quote only figures a cited query returned, or leave the figure out."]


# TC-014 (R-002, D-6)
def test_three_rejected_cannot_answer_calls_fail_the_run_with_todays_text(con, limits, tmp_path):
    result, _ = run(con, allowing(limits, 3), tmp_path, [decline("too_hard")] * 3)
    assert result.status == "failed" and result.reason == f"Answer rejected 3 times. Last reason: {FORM}"
    assert result.rejected_answers == 3 and result.answer == {}


def test_rejected_answers_of_both_kinds_share_the_limit(con, limits, tmp_path):
    turns = [submit(1.0, ids=("q9",)), decline("too_hard"), submit(1.0, ids=("q9",))]
    result, _ = run(con, allowing(limits, 3), tmp_path, turns)
    assert result.status == "failed" and result.rejected_answers == 3
    assert result.reason.startswith("Answer rejected 3 times. Last reason: Cite query ids from successful run_sql")


# TC-015, GD-111 (D-9, security F-6)
def test_no_call_is_processed_after_an_accepted_cannot_answer_in_the_same_turn(con, limits, tmp_path, replies):
    turn = one_turn(decline(), submit(1.0), call("run_sql", sql=EMEA_MARCH, purpose="march"),
                    decline("outside_dates", "The data starts on 2026-01-01."))
    result, _ = run(con, limits, tmp_path, [turn])
    assert [reply.content for reply in replies] == [ACCEPTED, ALREADY, ALREADY, ALREADY]
    assert not any(reply.is_error for reply in replies)
    assert result.status == "cannot_answer" and result.answer == GOOD
    assert result.tool_calls == 1 and result.rejected_answers == 0 and result.tool_errors == 0
    assert trace_events(tmp_path, "tool_result") == [] and len(trace_events(tmp_path, "cannot_answer_accepted")) == 1


def test_a_bad_call_after_an_accepted_cannot_answer_cannot_fail_the_run(con, limits, tmp_path, replies):
    broken = call("run_sql", sql="DELETE FROM orders", purpose="oops")
    turns = [decline("too_hard"), one_turn(decline(), decline("too_hard"), broken, broken, broken)]
    result, _ = run(con, limits, tmp_path, turns)
    assert result.status == "cannot_answer" and result.reason == ""
    assert result.rejected_answers == 1 and result.tool_errors == 0


def test_cannot_answer_after_an_accepted_submit_answer_is_not_processed(con, limits, tmp_path, replies):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), one_turn(submit(march_total(con)), decline("too_hard"))]
    result, _ = run(con, limits, tmp_path, turns)
    assert [reply.content for reply in replies[1:]] == [ACCEPTED, ALREADY] and not replies[-1].is_error
    assert result.status == "answered" and result.answer["headline_value"] == march_total(con)
    assert result.rejected_answers == 0 and result.tool_calls == 2


def test_two_submit_answer_calls_in_one_turn_behave_as_before(con, limits, tmp_path, replies):
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), one_turn(submit(march_total(con)), submit(123.0))]
    result, _ = run(con, allowing(limits, 3), tmp_path, turns)
    assert replies[1].content == ACCEPTED and replies[2].content.startswith("Answer rejected: headline_value 123.0")
    assert result.status == "answered" and result.rejected_answers == 1 and result.tool_calls == 3


# TC-017 (D-11)
def test_a_model_that_stops_early_gets_the_nudge_naming_both_finishes(con, limits, tmp_path):
    result, session = run(con, limits, tmp_path, [ModelTurn("It cannot be known.", [], "end"), decline()])
    assert session.notes == [NUDGE]
    assert result.status == "cannot_answer"


def test_the_unknown_tool_line_lists_cannot_answer(con, limits):
    outcome = warehouse_toolbox(con, limits).call("nope", {})
    assert outcome.is_error and outcome.content == UNKNOWN_TOOL


# TC-SEC-02a, GD-114 (security F-2)
def test_the_unknown_id_line_names_five_ids_of_24_characters(con, limits, tmp_path, replies):
    ids = [f"{number:02d}" + "x" * 198 for number in range(50)]
    named = [query_id[:24] for query_id in ids[:5]]
    line = (f"evidence_query_ids names queries that did not run: {named} and 45 more. "
            "Cite ids of successful queries, or leave it out.")
    result, _ = run(con, allowing(limits, 3), tmp_path, [decline(evidence_query_ids=ids)] * 3)
    assert rejections(replies) == [f"Answer rejected: {line}"] * 3
    assert result.status == "failed" and result.reason == f"Answer rejected 3 times. Last reason: {line}"
    assert "x" * 23 not in result.reason


# TC-005 (D-10, D-11): each reply the code makes is recorded in prompt.md.
def test_the_reply_literals_are_the_ones_in_prompt_md():
    assert loop_module.NUDGE == NUDGE
    for text in (FORM, NUDGE, ALREADY,
                 UNKNOWN_Q9.replace("['q9']", "[<ids>]"),
                 FIGURE_412.replace("['q1']", "[<ids>]").replace("412,000", "<figures>"),
                 UNKNOWN_TOOL.replace("nope", "<name>")):
        assert f'"{text}"' in PROMPT_MD


# E2E-002, GD-105 (R-002): the real command line; ask's limit is the config default of 3.
def test_ask_fails_after_three_cannot_answer_calls_with_an_unlisted_category(monkeypatch, tmp_path, curated_lake,
                                                                             capsys):
    config_file = project(tmp_path, curated_lake)
    code, _ = run_command(monkeypatch, config_file, [decline("too_hard")] * 3, "--as-of", "2026-05-14")
    assert code == 1
    assert f"No answer: Answer rejected 3 times. Last reason: {FORM}\n" in capsys.readouterr().out
