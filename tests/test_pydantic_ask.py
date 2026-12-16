"""The second version's `ask`, end to end on a scripted model (pydantic-agent T-003). Offline.

TC-042, TC-044 to TC-050, TC-SEC-02b.
"""

import dataclasses
import inspect
import json

import pytest

import harness.app
from harness import answer_gate
from harness.app import FREE_SQL_CAVEAT
from harness.config import load_config
from harness.lake import LakeError
from harness.loop import system_prompt
from harness.metrics import load_metrics
from harness.tools import CANNOT_ANSWER_FORM
from tests.pydantic_support import configure, retried, scripted_ask, scripted_model, tool_calls
from tests.test_agent_as_of import EMEA_MARCH, GD_001_VALUE, MAY_14, project

STAMP = " As of 2026-05-14."
TOTAL_SQL = {"sql": f"SELECT {GD_001_VALUE} AS net_revenue", "purpose": "total"}
TWO_STATEMENTS = {"sql": "SELECT 1; SELECT 2", "purpose": "two"}
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
PLAIN = "Net revenue is as the cited query shows."


def answer(value=GD_001_VALUE, text=PLAIN, ids=("q1",)):
    return {"answer": text, "headline_value": value, "evidence_query_ids": list(ids), "caveats": []}


def kinds(events):
    return [event["kind"] for event in events]


def test_tc042_the_model_gets_the_harness_prompt_and_the_question(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    _, _, model = scripted_ask(monkeypatch, config_file, [tool_calls(("cannot_answer", DECLINE))], as_of=MAY_14)
    assert model.offered[0].instructions == system_prompt(load_metrics(tmp_path / "metrics.toml"), MAY_14)
    assert model.requests[0] == [("UserPromptPart", None, None, "EMEA March?")]


def test_tc044_a_backed_answer_is_accepted_and_stamped_as_the_first_version_stamps_it(monkeypatch, tmp_path,
                                                                                      curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer()))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns, as_of=MAY_14)
    assert (result.status, result.reason, result.steps) == ("answered", "", 2)
    assert result.answer == {**answer(), "answer": PLAIN + STAMP, "as_of": "2026-05-14", "caveats": [FREE_SQL_CAVEAT]}
    assert set(result.usage) == {"input_tokens", "output_tokens"} and result.usage["input_tokens"] > 0
    accepted = events[-2]
    assert (accepted["kind"], accepted["answer"], accepted["as_of"]) == ("answer_accepted", answer(), "2026-05-14")


def test_tc044_an_answer_citing_a_metric_query_gets_no_free_sql_caveat(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("query_metric", EMEA_MARCH)), tool_calls(("submit_answer", answer()))]
    result, _, _ = scripted_ask(monkeypatch, config_file, turns)
    assert result.status == "answered"
    assert (result.answer["caveats"], result.answer["answer"]) == ([], PLAIN + STAMP)


def test_tc045_an_unbacked_headline_is_sent_back_by_the_harness_gate(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer(123.0))),
             tool_calls(("submit_answer", answer()))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    problem, _ = answer_gate.evidence_problem(answer(123.0), [])
    assert "123.0" in problem
    assert model.requests[2] == [("ToolReturnPart", "submit_answer", "retried", f"Answer rejected: {problem}")]
    assert (result.status, result.rejected_answers, result.text_rejections) == ("answered", 1, 0)
    assert result.answer["headline_value"] == GD_001_VALUE
    rejected = events[kinds(events).index("answer_rejected")]
    assert rejected["answer"] == answer(123.0)


def test_tc045_an_unbacked_figure_in_the_text_counts_as_a_text_rejection(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer(text="It grew by 777."))),
             tool_calls(("submit_answer", answer()))]
    result, _, model = scripted_ask(monkeypatch, config_file, turns)
    assert "777" in model.requests[2][0][3]
    assert (result.status, result.rejected_answers, result.text_rejections) == ("answered", 1, 1)


# D-8: the framework's own budget (one retry by default) must not end a run before the harness's counters.
# The harness's own limit is set above the four rejections scripted here; its default of 3 is TC-065's (T-004).
def test_tc045_the_frameworks_budgets_do_not_end_a_run_of_several_rejections(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_submit_attempts=9)
    turns = ([tool_calls(("run_sql", TWO_STATEMENTS))] * 4 + [tool_calls(("run_sql", TOTAL_SQL))]
             + [tool_calls(("submit_answer", answer(123.0)))] * 4 + [tool_calls(("submit_answer", answer()))])
    result, _, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.rejected_answers, result.tool_errors, result.steps) == ("answered", 4, 4, 10)


def test_tc046_a_malformed_cannot_answer_is_sent_back_and_a_valid_one_is_accepted(monkeypatch, tmp_path,
                                                                                  curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("cannot_answer", {**DECLINE, "reason_category": "too_hard"})),
             tool_calls(("cannot_answer", DECLINE))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert model.requests[1] == [("ToolReturnPart", "cannot_answer", "retried",
                                  f"Answer rejected: {CANNOT_ANSWER_FORM}")]
    assert (result.status, result.rejected_answers) == ("cannot_answer", 1)
    assert result.answer == {**DECLINE, "explanation": DECLINE["explanation"] + STAMP, "as_of": "2026-05-14"}
    accepted = events[-2]
    assert (accepted["kind"], accepted["reason_category"], accepted["answer"]) == (
        "cannot_answer_accepted", "not_in_data", DECLINE)


def test_tc047_the_trace_holds_the_first_versions_events_in_order(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("list_tables", {})), tool_calls(("describe_table", {"table": "fact_orders"})),
             tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer(123.0))),
             tool_calls(("submit_answer", answer()))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert kinds(events) == ["run_start", *["model_turn", "tool_result"] * 3, "model_turn", "answer_rejected",
                             "model_turn", "answer_accepted", "run_end"]
    start, first_turn, first_result, end = events[0], events[1], events[2], events[-1]
    assert (start["question"], start["as_of"], start["model"]["name"]) == ("EMEA March?", "2026-05-14", "local")
    assert first_turn["tool_calls"] == [{"name": "list_tables", "input": {}}]
    assert set(first_turn) == {"t", "kind", "text", "stop", "usage", "recovered_from_text", "tool_calls"}
    assert set(first_turn["usage"]) == {"input_tokens", "output_tokens"}
    assert set(first_result) == {"t", "kind", "name", "input", "output", "is_error"}
    assert (first_result["name"], first_result["input"], first_result["is_error"]) == ("list_tables", {}, False)
    assert events[6]["input"] == TOTAL_SQL and json.loads(events[6]["output"])["query_id"] == "q1"
    assert events[7]["tool_calls"] == [{"name": "submit_answer", "input": answer(123.0)}]
    assert (end["status"], end["reason"], end["usage"]) == ("answered", "", result.usage)
    written = "\n".join(path.read_text() for path in (tmp_path / "runs").glob("*.jsonl"))
    for forbidden in ("api_key", "sk-test-SECRET", "ModelResponse(", "ToolCallPart("):
        assert forbidden not in written


def test_tc047_tool_call_arguments_sent_as_json_text_are_traced_as_an_object(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", json.dumps(TOTAL_SQL))), tool_calls(("cannot_answer", json.dumps(DECLINE)))]
    result, events, _ = scripted_ask(monkeypatch, config_file, turns)
    assert result.status == "cannot_answer"
    assert events[1]["tool_calls"] == [{"name": "run_sql", "input": TOTAL_SQL}]
    assert events[3]["tool_calls"] == [{"name": "cannot_answer", "input": DECLINE}]


def test_tc047_an_echoed_run_prints_the_first_versions_summaries(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", TWO_STATEMENTS)), tool_calls(("run_sql", TOTAL_SQL)),
             tool_calls(("submit_answer", answer()))]
    scripted_ask(monkeypatch, config_file, turns, echo=True)
    printed = capsys.readouterr().out
    assert "model_turn     step 1: run_sql" in printed
    assert "tool_result    run_sql: ERROR " in printed
    assert "tool_result    run_sql: ok" in printed
    assert f"answer_accepted headline {GD_001_VALUE}" in printed
    assert "run_end        answered after 3 step(s), 3 tool call(s)" in printed


def test_tc048_the_run_result_counts_as_the_first_version_counts(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("run_sql", TWO_STATEMENTS)), tool_calls(("run_sql", TOTAL_SQL)),
             tool_calls(("submit_answer", answer(123.0))), tool_calls(("submit_answer", answer()))]
    result, _, _ = scripted_ask(monkeypatch, config_file, turns)
    assert (result.status, result.tool_calls, result.tool_errors) == ("answered", 4, 1)
    assert (result.recovered_tool_calls, result.model_retries, result.retry_wait_seconds) == (0, 0, 0)
    assert result.seconds > 0 and result.steps == 4


def test_tc049_ask_has_the_first_versions_signature_and_is_a_named_version():
    from pydantic_agent import app

    assert inspect.signature(app.ask) == inspect.signature(harness.app.ask)
    assert (app.PYDANTIC_AGENT.name, app.PYDANTIC_AGENT.ask) == ("pydantic_agent", app.ask)
    assert isinstance(app.PYDANTIC_AGENT, harness.app.AgentVersion)


def test_tc049_without_a_curated_file_nothing_is_opened_or_written(monkeypatch, tmp_path, curated_lake):
    from pydantic_agent import app

    config_file = project(tmp_path, curated_lake, days=())
    opened = []
    monkeypatch.setattr("pydantic_agent.app.open_model", lambda *arguments: opened.append(arguments))
    with pytest.raises(LakeError):
        app.ask(load_config(config_file), "EMEA March?", echo=False)
    assert opened == []
    assert not (tmp_path / "runs").exists()


class ClosingSpy:
    """Stands in for the DuckDB connection: passes everything through and notes that it was closed."""

    def __init__(self, connection, closed: list):
        self._connection, self._closed = connection, closed

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def close(self):
        self._closed.append(True)
        self._connection.close()


def spy_on_close(monkeypatch) -> list:
    from pydantic_agent import app

    closed, real_connect = [], app.connect
    monkeypatch.setattr("pydantic_agent.app.connect", lambda path: ClosingSpy(real_connect(path), closed))
    return closed


def test_tc049_the_connection_is_closed_after_a_normal_run(monkeypatch, tmp_path, curated_lake):
    closed = spy_on_close(monkeypatch)
    turns = [tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer()))]
    result, _, _ = scripted_ask(monkeypatch, project(tmp_path, curated_lake), turns)
    assert (result.status, closed) == ("answered", [True])


def test_tc049_an_error_in_the_run_is_not_swallowed_and_the_connection_is_still_closed(monkeypatch, tmp_path,
                                                                                       curated_lake):
    closed = spy_on_close(monkeypatch)

    def broken_run(agent, model, state, question):
        raise RuntimeError("the run broke")

    monkeypatch.setattr("pydantic_agent.app.run_agent", broken_run)
    with pytest.raises(RuntimeError, match="the run broke"):
        scripted_ask(monkeypatch, project(tmp_path, curated_lake), [])
    assert closed == [True]


IGNORED = [({"recover_text_tool_calls": True}, ["recover_text_tool_calls"]), ({"fallbacks": "default"}, ["fallbacks"]),
           ({"recover_text_tool_calls": True, "fallbacks": "default"}, ["recover_text_tool_calls", "fallbacks"]),
           ({}, [])]


@pytest.mark.parametrize("settings, named", IGNORED)
@pytest.mark.parametrize("echo", [True, False])
def test_tc050_a_setting_this_version_ignores_is_traced_once_and_shown_only_in_ask(monkeypatch, tmp_path,
                                                                                   curated_lake, capsys, settings,
                                                                                   named, echo):
    from pydantic_agent import app

    config = load_config(project(tmp_path, curated_lake))
    config = dataclasses.replace(config, model=dataclasses.replace(config.model, **settings))
    model = scripted_model([tool_calls(("cannot_answer", DECLINE))])
    monkeypatch.setattr("pydantic_agent.app.open_model", retried(model))
    result, path = app.ask(config, "EMEA March?", echo=echo)
    events = [json.loads(line) for line in path.read_text().splitlines()]
    ignored = [event for event in events if event["kind"] == "setting_ignored"]
    printed = [line for line in capsys.readouterr().out.splitlines() if "setting_ignored" in line]
    assert result.status == "cannot_answer"
    assert [event["settings"] for event in ignored] == ([named] if named else [])
    assert len(printed) == (1 if named and echo else 0)
    for name in named if echo else []:
        assert name in printed[0]
    if named:
        assert kinds(events)[:2] == ["run_start", "setting_ignored"]


def test_tc_sec_02b_an_answer_the_framework_drops_does_not_count_and_the_later_one_stands(monkeypatch, tmp_path,
                                                                                          curated_lake):
    config_file = project(tmp_path, curated_lake)
    turns = [tool_calls(("query_metric", EMEA_MARCH)),
             tool_calls(("run_sql", "{bad"), ("submit_answer", answer())),
             tool_calls(("cannot_answer", DECLINE))]
    result, events, model = scripted_ask(monkeypatch, config_file, turns)
    assert result.status == "cannot_answer"
    assert result.answer == {**DECLINE, "explanation": DECLINE["explanation"] + STAMP, "as_of": "2026-05-14"}
    order = kinds(events)
    dropped = order.index("answer_accepted")
    assert "answer_superseded" in order[dropped + 1:dropped + 3]
    assert events[order.index("answer_superseded")]["answer"] == answer()
    acceptances = [event for event in events if event["kind"] in ("answer_accepted", "cannot_answer_accepted")]
    assert (acceptances[-1]["kind"], acceptances[-1]["answer"]) == ("cannot_answer_accepted", DECLINE)
    assert order.count("answer_superseded") == 1 and order[-1] == "run_end"
    assert (result.rejected_answers, result.text_rejections) == (0, 0)
    # The call the framework sent back itself is one failed tool call, traced without the model's text (D-11).
    assert (result.tool_calls, result.tool_errors) == (4, 1)
    [sent_back] = [event for event in events if event["kind"] == "tool_result" and event["is_error"]]
    assert sent_back["name"] == "run_sql" and "{bad" not in json.dumps(sent_back)
    assert events[order.index("answer_superseded") - 1]["kind"] in ("answer_accepted", "tool_result")


def test_tc_sec_02b_a_final_result_the_gate_did_not_accept_is_an_error_not_an_answer(tmp_path):
    from types import SimpleNamespace

    from pydantic_agent.run import _accept_final_result
    from pydantic_agent.tools import RunState

    state = RunState(toolbox=None, limits=None, trace=None, profile=None)
    for pending in ((), ("answered", answer(123.0))):
        state.pending = pending
        with pytest.raises(RuntimeError, match="did not accept"):
            _accept_final_result(state, SimpleNamespace(output=answer()))
        assert (state.result.status, state.result.answer) == ("failed", {})
    state.pending = ("answered", answer())
    _accept_final_result(state, SimpleNamespace(output=answer()))
    assert (state.result.status, state.result.answer) == ("answered", answer())
