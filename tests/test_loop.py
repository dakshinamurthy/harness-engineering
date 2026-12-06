"""The loop driven by a scripted fake model, so no API or local server is needed."""

import itertools

import pytest

from harness.catalog import METRICS
from harness.loop import run_agent
from harness.models import ModelTurn, ModelUnavailable, ToolCall
from harness.tools import Toolbox
from harness.trace import Trace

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
    result = run_agent(session, Toolbox(con, limits), limits, Trace(tmp_path, "test", echo=False))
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
