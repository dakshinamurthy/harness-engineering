"""The second version's tools and answer gate on a scripted model (pydantic-agent T-003). Offline.

TC-040, TC-041, TC-043, TC-051, TC-SEC-03a, TC-SEC-07.
"""

import ast
import json
from pathlib import Path

import pytest
from pydantic_ai import Agent

from harness.compare_read import clean
from harness.config import ModelProfile
from harness.loop import ALREADY_ACCEPTED
from harness.metrics import load_metrics
from harness.model_retry import Waited
from harness.sql_runner import connect
from harness.tools import CANNOT_ANSWER_FORM, TOOL_SPECS, Toolbox
from harness.trace import Trace
from tests.legacy_metric_sql import PROJECT_METRICS
from tests.pydantic_support import retried, scripted_model, tool_calls
from tests.test_agent_as_of import EMEA_MARCH, GD_001_VALUE, MAY_14

PACKAGE = Path(__file__).resolve().parents[1] / "pydantic_agent"
DATA_TOOLS = ("list_tables", "describe_table", "query_metric", "run_sql")
FINISHING_TOOLS = ("submit_answer", "cannot_answer")
PROFILE = ModelProfile("local", "openai_compatible", "m", api_key="sk-test-SECRET")
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
NOT_OBJECTS = ["[]", '"x"', "1", "null", [1]]
NOT_AN_OBJECT_REPLY = "Arguments must be a JSON object."
UNFILTERED_SQL = {"sql": "SELECT COUNT(*) AS orders FROM fact_orders", "purpose": "count"}
TWO_STATEMENTS = {"sql": "SELECT 1; SELECT 2", "purpose": "two"}


@pytest.fixture
def toolbox(curated_lake, limits):
    connection = connect(curated_lake[MAY_14])
    yield Toolbox(connection, limits, load_metrics(PROJECT_METRICS), MAY_14)
    connection.close()


def run_scripted(tmp_path, toolbox, turns):
    """One run of the real agent and stepping loop on a scripted model: (result, trace events, model)."""
    from pydantic_agent.run import run_agent
    from pydantic_agent.tools import RunState, build_agent

    trace = Trace(tmp_path / "traces", "t", echo=False)
    state = RunState(toolbox, toolbox.limits, trace, PROFILE)
    scripted = scripted_model(turns)
    model = retried(scripted)(PROFILE, toolbox.limits, trace, Waited())
    result = run_agent(build_agent("SYSTEM"), model, state, "Q")
    return result, [json.loads(line) for line in trace.path.read_text().splitlines()], scripted


def tool_results(events):
    return [event for event in events if event["kind"] == "tool_result"]


def test_tc040_the_model_is_offered_exactly_the_six_tools_of_tool_specs(tmp_path, toolbox):
    _, _, model = run_scripted(tmp_path, toolbox, [tool_calls(("cannot_answer", DECLINE))])
    info = model.offered[0]
    assert tuple(tool.name for tool in info.function_tools) == DATA_TOOLS
    assert tuple(tool.name for tool in info.output_tools) == FINISHING_TOOLS
    offered = {tool.name: (tool.description, tool.parameters_json_schema)
               for tool in [*info.function_tools, *info.output_tools]}
    assert offered == {spec["name"]: (spec["description"], spec["input_schema"]) for spec in TOOL_SPECS}
    assert info.allow_text_output is False


def test_tc041_the_agent_is_built_with_nothing_the_security_review_ruled_out(tmp_path, toolbox):
    from pydantic_agent.tools import build_agent

    agent, bare = build_agent("SYSTEM"), Agent(output_type=str)
    assert agent.instrument is None
    assert agent.end_strategy == "graceful"
    assert agent.parallel_tool_call_execution_mode == bare.parallel_tool_call_execution_mode
    assert len(agent.toolsets) == 1
    assert repr(agent.root_capability) == repr(bare.root_capability)
    _, _, model = run_scripted(tmp_path, toolbox, [tool_calls(("cannot_answer", DECLINE))])
    info = model.offered[0]
    assert [tool.sequential for tool in info.function_tools] == [True] * 4
    assert info.model_request_parameters.native_tools == []


def test_tc043_data_tools_go_through_the_toolbox_and_its_texts_reach_the_model_unchanged(tmp_path, toolbox, limits):
    refusal = Toolbox(toolbox.con, limits, toolbox.metrics, MAY_14).call("run_sql", TWO_STATEMENTS)
    assert refusal.is_error
    turns = [tool_calls(("run_sql", TWO_STATEMENTS)), tool_calls(("run_sql", UNFILTERED_SQL)),
             tool_calls(("query_metric", EMEA_MARCH)), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = run_scripted(tmp_path, toolbox, turns)
    assert model.requests[1] == [("ToolReturnPart", "run_sql", "failed", refusal.content)]
    [(kind, name, outcome, content)] = model.requests[2]
    body = json.loads(content)
    assert (kind, name, outcome, body["query_id"]) == ("ToolReturnPart", "run_sql", "success", "q1")
    assert body["warnings"] and result.warnings == body["warnings"]
    assert json.loads(model.requests[3][0][3])["preview"] == [[GD_001_VALUE]]
    assert toolbox.metric_query_ids == {"q2"}
    assert list(toolbox.queries) == ["q1", "q2"]
    assert (result.tool_calls, result.tool_errors) == (4, 1)
    assert [event["is_error"] for event in tool_results(events)] == [True, False, False]
    assert tool_results(events)[0]["output"] == refusal.content


def test_tc051_after_an_accepted_cannot_answer_a_data_tool_is_not_run_and_not_counted(tmp_path, toolbox, monkeypatch):
    recorded = []
    monkeypatch.setattr(toolbox, "call", lambda name, arguments: recorded.append(name))
    turns = [tool_calls(("cannot_answer", DECLINE), ("run_sql", UNFILTERED_SQL))]
    result, events, _ = run_scripted(tmp_path, toolbox, turns)
    assert (result.status, result.answer) == ("cannot_answer", DECLINE)
    assert recorded == []
    assert (result.tool_calls, result.tool_errors) == (1, 0)
    assert tool_results(events) == []


def test_tc051_the_data_tool_is_answered_with_the_first_versions_text(toolbox, tmp_path):
    from pydantic_agent.tools import RunState, call_data_tool

    state = RunState(toolbox, toolbox.limits, Trace(tmp_path, "t", echo=False), PROFILE)
    state.pending = ("cannot_answer", DECLINE)
    assert call_data_tool(state, "id-1", "run_sql", UNFILTERED_SQL) == ALREADY_ACCEPTED
    assert toolbox.queries == {}


@pytest.mark.parametrize("arguments", NOT_OBJECTS)
@pytest.mark.parametrize("tool", DATA_TOOLS)
def test_tc_sec_03a_data_tool_arguments_that_are_not_an_object_are_one_failed_call(tmp_path, toolbox, tool, arguments):
    turns = [tool_calls((tool, arguments)), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = run_scripted(tmp_path, toolbox, turns)
    assert model.requests[1] == [("ToolReturnPart", tool, "failed", NOT_AN_OBJECT_REPLY)]
    assert (result.status, result.tool_errors, result.tool_calls) == ("cannot_answer", 1, 2)
    [traced] = tool_results(events)
    assert (traced["name"], traced["is_error"], traced["output"]) == (tool, True, NOT_AN_OBJECT_REPLY)
    assert toolbox.queries == {}


# Design D-5 (amendment A-1): for a finishing tool the marker object is a rejected finish, by the gate's form check.
@pytest.mark.parametrize("arguments", NOT_OBJECTS)
@pytest.mark.parametrize("tool", FINISHING_TOOLS)
def test_tc_sec_03a_finishing_arguments_that_are_not_an_object_are_one_rejected_finish(tmp_path, toolbox, tool,
                                                                                       arguments):
    turns = [tool_calls((tool, arguments)), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = run_scripted(tmp_path, toolbox, turns)
    [(kind, name, outcome, content)] = model.requests[1]
    assert (kind, name, outcome) == ("ToolReturnPart", tool, "retried")
    assert content.startswith("Answer rejected: ")
    if tool == "cannot_answer":
        assert content == f"Answer rejected: {CANNOT_ANSWER_FORM}"
    assert (result.status, result.rejected_answers, result.tool_errors) == ("cannot_answer", 1, 0)
    assert [event["kind"] for event in events].count("answer_rejected") == 1


def test_tc_sec_03a_the_gate_refuses_anything_that_is_not_an_object_before_reading_it(toolbox, tmp_path):
    from pydantic_agent.tools import RunState, finish_problem

    state = RunState(toolbox, toolbox.limits, Trace(tmp_path, "t", echo=False), PROFILE)
    for tool in FINISHING_TOOLS:
        for arguments in ([], "x", 1, None):
            assert finish_problem(state, tool, arguments) == (NOT_AN_OBJECT_REPLY, [])


WRONG_TYPES = [("run_sql", {"sql": ["SELECT 1"], "purpose": "p"}), ("run_sql", {"sql": 1, "purpose": "p"}),
               ("run_sql", {"sql": None, "purpose": "p"}), ("describe_table", {"table": ["fact_orders"]})]


@pytest.mark.parametrize("tool, arguments", WRONG_TYPES)
def test_tc_sec_03a_an_argument_of_the_wrong_type_is_one_failed_call_and_no_exception(tmp_path, toolbox, tool,
                                                                                      arguments):
    turns = [tool_calls((tool, arguments)), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = run_scripted(tmp_path, toolbox, turns)
    [(kind, name, outcome, content)] = model.requests[1]
    assert (kind, name, outcome) == ("ToolReturnPart", tool, "failed")
    kind_of_error, _, text = content.removeprefix(f"{tool} failed: ").partition(": ")
    assert content.startswith(f"{tool} failed: ") and kind_of_error.isidentifier() and len(text) <= 80
    assert (result.status, result.tool_errors, result.tool_calls) == ("cannot_answer", 1, 2)
    [traced] = tool_results(events)
    assert (traced["is_error"], traced["output"]) == (True, content)


def test_tc_sec_03a_an_exceptions_text_is_cleaned_and_cut_to_80_characters(tmp_path, toolbox, monkeypatch):
    hostile = "\x1b[2J\rHeadline: lots " + "x" * 500

    def explode(name, arguments):
        raise RuntimeError(hostile)

    monkeypatch.setattr(toolbox, "call", explode)
    turns = [tool_calls(("list_tables", {})), tool_calls(("cannot_answer", DECLINE))]
    result, events, model = run_scripted(tmp_path, toolbox, turns)
    expected = f"list_tables failed: RuntimeError: {clean(hostile, 80)}"
    assert model.requests[1] == [("ToolReturnPart", "list_tables", "failed", expected)]
    assert "\x1b" not in json.dumps(events, ensure_ascii=False)
    assert (result.status, result.tool_errors) == ("cannot_answer", 1)


def test_tc_sec_07_no_module_of_the_package_imports_duckdb():
    modules = sorted(PACKAGE.glob("*.py"))
    assert {"tools.py", "run.py", "app.py"} <= {module.name for module in modules}
    for module in modules:
        for node in ast.walk(ast.parse(module.read_text())):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            assert not [name for name in names if name.split(".")[0] == "duckdb"], module.name


def test_tc_sec_07_two_data_calls_in_one_turn_run_one_after_the_other_in_the_models_order(tmp_path, toolbox,
                                                                                         monkeypatch):
    real_call, inside, seen = toolbox.call, [], []

    def one_at_a_time(name, arguments):
        assert not inside, "a second data tool call started before the first ended"
        inside.append(name)
        seen.append(arguments["purpose"])
        outcome = real_call(name, arguments)
        inside.pop()
        return outcome

    monkeypatch.setattr(toolbox, "call", one_at_a_time)
    first, second = {"sql": "SELECT 1 AS a", "purpose": "first"}, {"sql": "SELECT 2 AS b", "purpose": "second"}
    turns = [tool_calls(("run_sql", first), ("run_sql", second)), tool_calls(("cannot_answer", DECLINE))]
    result, events, _ = run_scripted(tmp_path, toolbox, turns)
    assert seen == ["first", "second"]
    assert [event["input"]["purpose"] for event in tool_results(events)] == ["first", "second"]
    assert [toolbox.queries[query_id].rows for query_id in ("q1", "q2")] == [[(1,)], [(2,)]]
    assert result.tool_calls == 3
