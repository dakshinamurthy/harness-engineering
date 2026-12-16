"""The second version stops at the harness's limits with the first version's words (pydantic-agent T-004). Offline.

TC-060 to TC-065, TC-SEC-02a.
"""

from harness.tools import Toolbox
from tests.pydantic_support import configure, scripted_ask, text_turn, tool_calls
from tests.test_agent_as_of import EMEA_MARCH, GD_001_VALUE, project

TWO_STATEMENTS = {"sql": "SELECT 1; SELECT 2", "purpose": "two"}
TOTAL_SQL = {"sql": f"SELECT {GD_001_VALUE} AS net_revenue", "purpose": "total"}
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
BAD_DECLINE = {"reason_category": "no_such_category", "explanation": "x"}
REFUSED_SQL = tool_calls(("run_sql", TWO_STATEMENTS))
LIST_TABLES = tool_calls(("list_tables", {}))
KEPT_STOPPING = "The model kept stopping without submitting an answer."


def answer(value=GD_001_VALUE, ids=("q1",)):
    return {"answer": "Net revenue is as the cited query shows.", "headline_value": value,
            "evidence_query_ids": list(ids), "caveats": []}


UNBACKED = tool_calls(("submit_answer", answer(123.0, ids=("q9",))))


def problem_sent_back(model, request: int) -> str:
    """The gate's problem with the finish before this request; the same finish again has the same problem."""
    [reply] = [content for _, _, _, content in model.requests[request] if str(content).startswith("Answer rejected: ")]
    return reply.removeprefix("Answer rejected: ")


def kinds(events):
    return [event["kind"] for event in events]


def assert_failed(result, events, reason):
    assert (result.status, result.reason, result.answer) == ("failed", reason, {})
    assert kinds(events)[-2:] == ["run_failed", "run_end"]
    assert (events[-1]["status"], events[-1]["reason"]) == ("failed", reason)


def test_tc060_the_third_failed_tool_call_stops_the_run_and_the_model_is_not_asked_again(monkeypatch, tmp_path,
                                                                                         curated_lake, capsys):
    config_file = configure(project(tmp_path, curated_lake), max_tool_errors=3)
    turns = [REFUSED_SQL, tool_calls(("describe_table", {"table": "no_such_table"})),
             tool_calls(("query_metric", {"metric": "no_such_metric"})), LIST_TABLES, LIST_TABLES]
    result, events, model = scripted_ask(monkeypatch, config_file, turns, echo=True)
    assert_failed(result, events, "3 failed tool calls; stopping.")
    assert "run_failed     3 failed tool calls; stopping.\n" in capsys.readouterr().out
    assert len(model.requests) == 3
    assert (result.tool_errors, result.steps) == (3, 3)


def test_tc061_failures_the_framework_makes_itself_are_counted_and_traced(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("no_such_tool", {})), tool_calls(("run_sql", "{bad")), tool_calls(("cannot_answer", DECLINE))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.tool_errors) == ("cannot_answer", 2)
    failures = [event for event in events if event["kind"] == "tool_result" and event["is_error"]]
    assert [event["name"] for event in failures] == ["no_such_tool", "run_sql"]


def test_tc061_failures_the_framework_makes_itself_reach_the_limit(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_tool_errors=2)
    turns = [tool_calls(("no_such_tool", {})), tool_calls(("run_sql", "{bad")), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert_failed(result, events, "2 failed tool calls; stopping.")
    assert len(model.requests) == 2


def test_tc062_the_third_rejected_finish_stops_the_run_with_its_problem(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_submit_attempts=3)
    result, events, model = scripted_ask(monkeypatch, config_file, [UNBACKED] * 4)
    assert_failed(result, events, "Answer rejected 3 times. Last reason: " + problem_sent_back(model, 1))
    assert kinds(events).count("answer_rejected") == 3
    assert len(model.requests) == 3 and result.rejected_answers == 3


def test_tc062_rejected_declines_and_rejected_answers_share_the_one_count(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_submit_attempts=3)
    turns = [tool_calls(("cannot_answer", BAD_DECLINE)), UNBACKED, UNBACKED, UNBACKED]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert problem_sent_back(model, 1) != problem_sent_back(model, 2)
    assert_failed(result, events, "Answer rejected 3 times. Last reason: " + problem_sent_back(model, 2))
    assert len(model.requests) == 3


def test_tc063_two_replies_with_no_tool_call_are_tolerated_and_traced_as_nudges(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [text_turn("I think"), text_turn("so"), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert result.status == "cannot_answer"
    assert kinds(events).count("nudge") == 2
    assert (result.rejected_answers, result.tool_errors, result.tool_calls) == (0, 0, 1)
    # The framework's fixed text, which cannot be set (D-10).
    assert "Please include your response in a tool call." in model.requests[1][0][3]


def test_tc063_the_third_reply_with_no_tool_call_fails_the_run(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [text_turn("a"), LIST_TABLES, text_turn("b"), text_turn("c"), LIST_TABLES]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert_failed(result, events, KEPT_STOPPING)
    assert len(model.requests) == 4 and kinds(events).count("nudge") == 2
    assert (result.rejected_answers, result.tool_errors) == (0, 0)


def test_tc064_the_step_budget_ends_the_run_after_exactly_that_many_requests(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_steps=4)
    result, events, model = scripted_ask(monkeypatch, config_file, [LIST_TABLES] * 6)
    assert_failed(result, events, "Step budget of 4 used up without an accepted answer.")
    assert result.steps == 4 and len(model.requests) == 4


def test_tc065_the_three_counts_are_separate_and_no_framework_budget_ends_the_run(monkeypatch, tmp_path,
                                                                                  curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_steps=20, max_tool_errors=3, max_submit_attempts=3)
    turns = [REFUSED_SQL, REFUSED_SQL, UNBACKED, UNBACKED, text_turn("a"), text_turn("b"),
             tool_calls(("query_metric", EMEA_MARCH)), tool_calls(("submit_answer", answer()))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.reason) == ("answered", "")
    assert (result.tool_errors, result.rejected_answers, kinds(events).count("nudge")) == (2, 2, 2)
    assert "run_failed" not in kinds(events)


def test_tc_sec_02a_a_failing_call_after_an_accepted_decline_cannot_fail_the_run(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_tool_errors=3)
    seen = []
    real_call = Toolbox.call

    def recorded(self, name, arguments):
        seen.append(name)
        return real_call(self, name, arguments)

    monkeypatch.setattr(Toolbox, "call", recorded)
    turns = [REFUSED_SQL, REFUSED_SQL, tool_calls(("cannot_answer", DECLINE), ("run_sql", TWO_STATEMENTS))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.reason, result.tool_errors) == ("cannot_answer", "", 2)
    assert seen == ["run_sql", "run_sql"]
    assert "run_failed" not in kinds(events)


def test_tc_sec_02a_a_failing_call_before_the_decline_in_the_same_turn_still_stops_the_run(monkeypatch, tmp_path,
                                                                                           curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_tool_errors=3)
    turns = [REFUSED_SQL, REFUSED_SQL, tool_calls(("run_sql", TWO_STATEMENTS), ("cannot_answer", DECLINE))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert_failed(result, events, "3 failed tool calls; stopping.")
    assert "cannot_answer_accepted" not in kinds(events)
