"""Cases the code review of pydantic-agent found untested (review-code.md findings 1 and 7). Offline."""

import json

from pydantic_ai.messages import ToolCallPart

from harness.loop import ALREADY_ACCEPTED
from tests.pydantic_support import configure, scripted_ask, tool_calls
from tests.test_agent_as_of import EMEA_MARCH, project

DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}


def same_id_turn(name, arguments) -> list:
    """One tool call with the id a simple server gives every call: ids are unique only within one reply."""
    return [ToolCallPart(name, arguments, tool_call_id="call_0")]


def kinds(events):
    return [event["kind"] for event in events]


# Finding 1: a framework-made failure whose id an earlier turn already used is still counted and traced.
def test_framework_made_failures_reach_the_limit_when_every_turn_reuses_one_tool_call_id(monkeypatch, tmp_path,
                                                                                        curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_tool_errors=2)
    turns = [same_id_turn("list_tables", {}), *[same_id_turn("no_such_tool", {})] * 3,
             same_id_turn("cannot_answer", DECLINE)]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.reason, result.answer) == ("failed", "2 failed tool calls; stopping.", {})
    assert (result.tool_calls, result.tool_errors, len(model.requests)) == (3, 2, 3)
    failures = [event for event in events if event["kind"] == "tool_result" and event["is_error"]]
    assert [event["name"] for event in failures] == ["no_such_tool", "no_such_tool"]
    assert kinds(events)[-2:] == ["run_failed", "run_end"]


def test_a_reused_id_does_not_count_a_call_of_ours_twice(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    refused = same_id_turn("run_sql", {"sql": "SELECT 1; SELECT 2", "purpose": "two"})
    turns = [refused, same_id_turn("run_sql", "{bad"), refused, same_id_turn("cannot_answer", DECLINE)]
    result, _, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.tool_calls, result.tool_errors) == ("cannot_answer", 4, 3)


# Finding 7 (security F-2): a dropped answer stops being pending, so the turns after it are ordinary turns.
def test_after_a_dropped_decline_a_data_tool_runs_again_and_the_drop_is_traced_once(monkeypatch, tmp_path,
                                                                                    curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", "{bad"), ("cannot_answer", DECLINE)),
             tool_calls(("query_metric", EMEA_MARCH)), tool_calls(("list_tables", {})),
             tool_calls(("cannot_answer", DECLINE))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert result.status == "cannot_answer"
    assert kinds(events).count("answer_superseded") == 1
    ran = [event["name"] for event in events if event["kind"] == "tool_result" and not event["is_error"]]
    assert ran == ["query_metric", "list_tables"]
    sent_to_model = json.dumps(model.requests[2:], default=str)
    assert ALREADY_ACCEPTED not in sent_to_model
    # run_sql sent back by the framework, the dropped decline, two data tools, the decline that stands.
    assert (result.tool_calls, result.tool_errors) == (5, 1)

