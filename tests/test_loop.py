"""The loop driven by a scripted fake model, so no API or local server is needed."""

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
