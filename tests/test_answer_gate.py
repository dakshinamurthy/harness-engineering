"""The answer gate as an importable module (feature pydantic-agent, T-001, design D-2). Offline.

Every expected message below is a literal copied from harness/loop.py on main, so moving the gate
cannot change a character of what the model is told (contract I-4).
"""

import ast
import dataclasses
from pathlib import Path

import pytest

from harness import answer_gate
from harness import loop as loop_module
from harness.loop import AgentRun
from tests.test_answer_figures import result_of
from tests.test_loop import EMEA_MARCH, call, march_total, run, submit

HARNESS = Path(__file__).resolve().parents[1] / "harness"
QUERIES = {"q1": result_of([[399971.56]])}
GOOD = {"answer": "EMEA March net revenue was 399,971.56.", "headline_value": 399971.56,
        "evidence_query_ids": ["q1"], "caveats": []}
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
NOT_TEXT = "answer must be text and caveats must be a list of text."
FIGURES_ADVICE = ("Copy figures from the cited results (rounding to within 5% is fine) and cite every query you quote. "
                  "Compute any new figure with run_sql and cite that query, or leave the figure out.")
HEADLINE_123 = ("headline_value 123.0 does not appear in the results of ['q1']. "
                "Compute it in SQL and cite that query.")
FIGURE_412 = f"these figures in answer or caveats are not in the results of ['q1']: 412,000. {FIGURES_ADVICE}"
CANNOT_ANSWER_FORM = ("cannot_answer needs reason_category (one of not_in_data, outside_dates, out_of_scope) and "
                      "explanation (one or two plain sentences, as text); evidence_query_ids is optional.")

# TC-001: one problem of form each, with the text the loop gives for it on main.
BAD_FORM = {
    "a missing key": ({key: value for key, value in GOOD.items() if key != "caveats"},
                      "Bad arguments for submit_answer: missing ['caveats'], unknown none."),
    "an unknown key": ({**GOOD, "confidence": 1},
                       "Bad arguments for submit_answer: missing none, unknown ['confidence']."),
    "a headline as text": ({**GOOD, "headline_value": "399,971.56"},
                           "headline_value must be a number, not text or another type; got '399,971.56'."),
    "a headline of True": ({**GOOD, "headline_value": True},
                           "headline_value must be a number, not text or another type; got True."),
    "an answer that is not text": ({**GOOD, "answer": 5}, NOT_TEXT),
    "caveats that are not a list of text": ({**GOOD, "caveats": "none"}, NOT_TEXT),
    "no ids": ({**GOOD, "evidence_query_ids": []},
               "Cite query ids from successful run_sql calls; unknown or missing: none cited."),
    "an id that did not run": ({**GOOD, "evidence_query_ids": ["q1", "q9"]},
                               "Cite query ids from successful run_sql calls; unknown or missing: ['q9']."),
}


# TC-001
@pytest.mark.parametrize("answer, problem", BAD_FORM.values(), ids=BAD_FORM.keys())
def test_form_problem_gives_the_loops_text_for_each_problem_of_form(answer, problem):
    assert answer_gate.form_problem(answer, QUERIES) == problem


# TC-001
def test_form_problem_of_a_well_formed_answer_is_empty():
    assert answer_gate.form_problem(GOOD, QUERIES) == ""


# Contract I-4: the order of the checks is part of the gate. Each answer breaks two checks; the earlier one is told.
TWO_PROBLEMS = {
    "an unknown key and a text headline": ({**GOOD, "confidence": 1, "headline_value": "x"},
                                           "Bad arguments for submit_answer: missing none, unknown ['confidence']."),
    "a text headline and an answer that is not text": (
        {**GOOD, "headline_value": "x", "answer": 5},
        "headline_value must be a number, not text or another type; got 'x'."),
    "a text headline and no ids": ({**GOOD, "headline_value": "x", "evidence_query_ids": []},
                                   "headline_value must be a number, not text or another type; got 'x'."),
    "an answer that is not text and no ids": ({**GOOD, "answer": 5, "evidence_query_ids": []}, NOT_TEXT),
}


@pytest.mark.parametrize("answer, problem", TWO_PROBLEMS.values(), ids=TWO_PROBLEMS.keys())
def test_form_problem_reports_the_first_of_two_problems_in_the_gates_order(answer, problem):
    assert answer_gate.form_problem(answer, QUERIES) == problem


# TC-002
def test_evidence_problem_names_a_headline_no_result_holds():
    answer = {**GOOD, "answer": "EMEA March net revenue.", "headline_value": 123.0}
    assert answer_gate.evidence_problem(answer, [QUERIES["q1"]]) == (HEADLINE_123, [])


# TC-002
def test_evidence_problem_names_a_figure_in_the_text_no_result_holds():
    answer = {**GOOD, "answer": "It was 412,000."}
    assert answer_gate.evidence_problem(answer, [QUERIES["q1"]]) == (FIGURE_412, ["412,000"])


# TC-002 (N-3): a wrong headline with an unbacked figure is one reason.
def test_evidence_problem_joins_both_problems_with_also():
    answer = {**GOOD, "answer": "It was 412,000.", "headline_value": 123.0}
    problem, figures = answer_gate.evidence_problem(answer, [QUERIES["q1"]])
    assert problem == f"{HEADLINE_123} Also, {FIGURE_412}" and figures == ["412,000"]


# TC-002
def test_evidence_problem_of_a_backed_answer_is_empty():
    assert answer_gate.evidence_problem(GOOD, [QUERIES["q1"]]) == ("", [])


# TC-003
def test_decline_problem_names_five_unknown_ids_cut_to_24_characters_and_counts_the_rest():
    unknown = [f"{number}" * 40 for number in range(7)]
    problem, figures = answer_gate.decline_problem({**DECLINE, "evidence_query_ids": unknown}, QUERIES)
    named = [query_id[:24] for query_id in unknown[:5]]
    assert problem == (f"evidence_query_ids names queries that did not run: {named} and 2 more. "
                       "Cite ids of successful queries, or leave it out.")
    assert figures == []


# TC-003
def test_decline_problem_names_an_unbacked_figure_in_the_explanation():
    answer = {**DECLINE, "explanation": "Revenue was 412,000 but there is no cost data.",
              "evidence_query_ids": ["q1"]}
    assert answer_gate.decline_problem(answer, QUERIES) == (
        "these figures in explanation are not in the results of ['q1']: 412,000. "
        "Quote only figures a cited query returned, or leave the figure out.", ["412,000"])


# TC-003
def test_decline_problem_of_a_clean_decline_is_empty():
    assert answer_gate.decline_problem(DECLINE, QUERIES) == ("", [])


# TC-003, TC-005: the form check comes first, so no argument is read before it passed.
def test_decline_problem_of_an_unlisted_category_is_the_form_line():
    assert answer_gate.decline_problem({**DECLINE, "reason_category": "too_hard"}, QUERIES) == (CANNOT_ANSWER_FORM, [])


def imported_modules(path):
    """Every module a file imports, as dotted names ('harness.loop' for `from harness import loop`)."""
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        if isinstance(node, ast.ImportFrom):
            names += [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
    return names


# TC-004: moved, not copied.
def test_the_gate_rules_live_in_answer_gate_and_no_longer_in_the_loop():
    for name in ("_headline_problem", "_text_problem", "_named", "_figures_problem"):
        assert not hasattr(loop_module, name), name
    for name in ("_evidence_problem", "_explanation_problem", "_citation_problem"):
        assert not hasattr(AgentRun, name), name
    assert hasattr(AgentRun, "_cited_results")
    for name in ("NUDGE", "SYSTEM_PROMPT", "ALREADY_ACCEPTED"):
        assert isinstance(getattr(loop_module, name), str), name
    assert (answer_gate.FIGURES_NAMED, answer_gate.FIGURE_CHARACTERS) == (5, 24)
    assert "harness.loop" not in imported_modules(HARNESS / "answer_gate.py")


# TC-005
@pytest.mark.usefixtures("warehouse_tables")
def test_the_loop_sends_back_the_gates_text_behind_answer_rejected(con, limits, tmp_path):
    limits = dataclasses.replace(limits, max_submit_attempts=3)
    total = march_total(con)
    unbacked, too_hard = submit(123.0), call("cannot_answer", reason_category="too_hard", explanation="No.")
    turns = [call("run_sql", sql=EMEA_MARCH, purpose="march"), unbacked, too_hard, submit(total)]
    result, session = run(con, limits, tmp_path, turns)
    results = [result_of([[total]], ["net"])]
    expected = [answer_gate.evidence_problem(unbacked.tool_calls[0].input, results)[0],
                answer_gate.decline_problem(too_hard.tool_calls[0].input, {})[0]]
    assert all(expected)
    replies = [session.tool_results[step][0].content for step in (1, 2)]
    assert replies == [f"Answer rejected: {problem}" for problem in expected]
    assert result.status == "answered" and result.rejected_answers == 2
