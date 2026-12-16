"""The same scripted replies give the same result in both versions (pydantic-agent T-005, R-013). Offline.

TC-081, TC-082. Each script is written once as neutral turns, lists of (tool name, arguments), and turned into
the first version's scripted session and the second version's scripted model (design D-18). The corners the
README lists as known differences are not scripted here.
"""

import pytest

import harness.app
import pydantic_agent.app
from harness.config import load_config
from harness.evals import load_questions, outcome_of
from tests.pydantic_support import as_function_model, as_session, configure, retried
from tests.test_agent_as_of import MAY_14, project
from tests.test_eval_scorecard import GOLDEN, curated_files, golden_sql, golden_value  # noqa: F401

ANSWERABLE, UNANSWERABLE = "emea-march", "emea-profit-march"
GUESS_SQL = {"sql": "SELECT CAST(123 AS DOUBLE) AS n", "purpose": "guess"}
TWO_STATEMENTS = {"sql": "SELECT 1; SELECT 2", "purpose": "two"}
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
COUNTS = ("steps", "tool_calls", "rejected_answers", "text_rejections", "tool_errors", "recovered_tool_calls")


def submit(value):
    return ("submit_answer", {"answer": "EMEA March net revenue.", "headline_value": value,
                              "evidence_query_ids": ["q1"], "caveats": []})


def scripts():
    """Outcome -> (golden question id, neutral turns). Built in a test: the right figure needs the lake."""
    right = golden_value(ANSWERABLE)
    # 5.0 is in no result, so neither version accepts it (TC-081).
    unbacked = [submit(5.0)]
    return {
        "correct": (ANSWERABLE, [[("run_sql", {"sql": golden_sql(ANSWERABLE), "purpose": "answer"})],
                                 [submit(right)]]),
        "wrong_number": (ANSWERABLE, [[("run_sql", TWO_STATEMENTS)], [("run_sql", GUESS_SQL)], unbacked,
                                      [submit(123.0)]]),
        "declined_rightly": (UNANSWERABLE, [[("list_tables", {})], [("cannot_answer", DECLINE)]]),
        "declined_wrongly": (ANSWERABLE, [[("cannot_answer", DECLINE)]]),
        "failed": (ANSWERABLE, [[("run_sql", GUESS_SQL)], unbacked, unbacked]),
    }


def both_results(monkeypatch, config_file, question, turns):
    """One question through each version on the same project, each fed the same turns."""
    config = load_config(config_file)
    monkeypatch.setattr("harness.app.open_session", lambda *arguments: as_session(turns))
    monkeypatch.setattr("pydantic_agent.app.open_model", retried(as_function_model(turns)))
    first, _ = harness.app.ask(config, question, echo=False, trace_label="first", as_of=MAY_14)
    second, _ = pydantic_agent.app.ask(config, question, echo=False, trace_label="second", as_of=MAY_14)
    return first, second


# TC-081 (R-013, N-3, G-3), TC-082
@pytest.mark.parametrize("outcome", ["correct", "wrong_number", "declined_rightly", "declined_wrongly", "failed"])
def test_tc081_the_same_turns_give_the_same_outcome_in_both_versions(outcome, monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_submit_attempts=2)
    question_id, turns = scripts()[outcome]
    question = next(question for question in load_questions(GOLDEN) if question["id"] == question_id)
    expected = None if "unanswerable" in question else golden_value(question_id)
    first, second = both_results(monkeypatch, config_file, question["question"], turns)
    assert outcome_of(question, expected, first) == outcome_of(question, expected, second) == outcome
    assert (first.status, first.answer, first.reason) == (second.status, second.answer, second.reason)
    # TC-082: the counts a scorecard row holds. A difference here is reported, not fixed by changing a count.
    assert [getattr(first, name) for name in COUNTS] == [getattr(second, name) for name in COUNTS]
    assert first.warnings == second.warnings
    # The scripts do reach the gate and a failing tool: (rejected answers, failed tool calls) of each.
    assert (first.rejected_answers, first.tool_errors) == {"wrong_number": (1, 1), "failed": (2, 0)}.get(outcome, (0, 0))
