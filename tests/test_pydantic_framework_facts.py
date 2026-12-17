"""What PydanticAI 2.81.0 does, as the design assumes it (pydantic-agent T-002, TC-022 to TC-031, TC-038).

These test the framework, not our code: each builds a small agent from `TOOL_SPECS` with the constructors
the design names. If one fails, a design fact is wrong and the build stops (plan P-5).
"""

import asyncio

import openai
import pytest
from pydantic_ai import Agent, ModelRetry, StructuredDict, Tool, ToolOutput
from pydantic_ai.exceptions import ToolFailed, UsageLimitExceeded
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from harness.tools import TOOL_SPECS
from tests.pydantic_support import scripted_model, text_turn, tool_calls

SPEC = {spec["name"]: spec for spec in TOOL_SPECS}
DATA_TOOLS = ("list_tables", "describe_table", "query_metric", "run_sql")
FINISHING_TOOLS = ("submit_answer", "cannot_answer")
GOOD = {"headline_value": 1.0, "answer": "a", "caveats": [], "evidence_query_ids": ["q1"]}
DECLINE = {"reason_category": "not_in_data", "explanation": "no"}
SQL = {"sql": "select 1", "purpose": "p"}
RETRY_WINS_NOTE = "Output not used as the final result - addressing tool retries from this round first."


class Stop(Exception):
    """An exception of our own, as `RunStopped` will be (D-9)."""


def build_agent(behaviour=lambda name, arguments: "ok", validator=None, retries=None) -> Agent:
    def data_tool(name):
        async def call(**arguments):
            return behaviour(name, arguments)
        return Tool.from_schema(function=call, name=name, description=SPEC[name]["description"],
                                json_schema=SPEC[name]["input_schema"], sequential=True)

    outputs = [ToolOutput(StructuredDict(SPEC[name]["input_schema"]), name=name, description=SPEC[name]["description"])
               for name in FINISHING_TOOLS]
    budgets = {"retries": retries} if retries is not None else {}
    agent = Agent(output_type=outputs, instructions="SYSTEM", tools=[data_tool(name) for name in DATA_TOOLS], **budgets)
    if validator is not None:
        agent.output_validator(validator)
    return agent


def refuse(name, arguments):
    raise ToolFailed("Query refused: X")


def reject_headline_two(ctx, output):
    if output.get("headline_value") == 2.0:
        raise ModelRetry("Answer rejected: X")
    return output


BAD = {**GOOD, "headline_value": 2.0}


def test_tc022_the_model_is_offered_the_six_tools_exactly_as_tool_specs_has_them():
    model = scripted_model([tool_calls(("submit_answer", GOOD))])
    build_agent().run_sync("Q", model=model)
    info = model.offered[0]
    assert tuple(tool.name for tool in info.function_tools) == DATA_TOOLS
    assert tuple(tool.name for tool in info.output_tools) == FINISHING_TOOLS
    offered = {tool.name: (tool.description, tool.parameters_json_schema)
               for tool in [*info.function_tools, *info.output_tools]}
    assert offered == {spec["name"]: (spec["description"], spec["input_schema"]) for spec in TOOL_SPECS}


def test_tc023_tool_failed_text_reaches_the_model_unchanged_and_uses_no_framework_budget():
    model = scripted_model([tool_calls(("run_sql", SQL))] * 8 + [tool_calls(("submit_answer", GOOD))])
    result = build_agent(refuse).run_sync("Q", model=model)
    assert result.output == GOOD
    assert model.requests[1:] == [[("ToolReturnPart", "run_sql", "failed", "Query refused: X")]] * 8


def test_tc024_a_rejection_from_the_output_validator_reaches_the_model_unchanged():
    finished_by = []

    def gate(ctx, output):
        finished_by.append(ctx.tool_name)
        return reject_headline_two(ctx, output)

    model = scripted_model([tool_calls(("submit_answer", BAD)), tool_calls(("cannot_answer", DECLINE))])
    result = build_agent(validator=gate).run_sync("Q", model=model)
    assert model.requests[1] == [("ToolReturnPart", "submit_answer", "retried", "Answer rejected: X")]
    assert finished_by == ["submit_answer", "cannot_answer"]
    assert result.output == DECLINE


def test_tc025_finishing_arguments_arrive_as_sent_and_the_first_finishing_call_of_a_turn_wins():
    received = []

    def gate(ctx, output):
        received.append(output)
        return output

    as_text = {**GOOD, "headline_value": "12"}
    build_agent(validator=gate).run_sync("Q", model=scripted_model([tool_calls(("submit_answer", as_text))]))
    assert received == [as_text]

    both = [("submit_answer", GOOD), ("cannot_answer", DECLINE)]
    assert build_agent().run_sync("Q", model=scripted_model([tool_calls(*both)])).output == GOOD
    assert build_agent().run_sync("Q", model=scripted_model([tool_calls(*reversed(both))])).output == DECLINE


def test_tc026_with_high_budgets_only_the_request_limit_ends_a_run():
    eight = UsageLimits(request_limit=8)
    budgets = {"tools": 8, "output": 8}

    failed = [tool_calls(("run_sql", SQL))] * 4 + [tool_calls(("describe_table", {"table": "t"}))] * 3
    model = scripted_model(failed + [tool_calls(("submit_answer", GOOD))])
    assert build_agent(refuse, retries=budgets).run_sync("Q", model=model, usage_limits=eight).output == GOOD

    model = scripted_model([tool_calls(("submit_answer", BAD))] * 7 + [tool_calls(("submit_answer", GOOD))])
    agent = build_agent(validator=reject_headline_two, retries=budgets)
    assert agent.run_sync("Q", model=model, usage_limits=eight).output == GOOD

    model = scripted_model([tool_calls(("list_tables", {}))] * 9)
    with pytest.raises(UsageLimitExceeded):
        build_agent(retries=budgets).run_sync("Q", model=model, usage_limits=eight)
    assert len(model.requests) == 8


def test_tc027_a_reply_with_no_tool_call_gets_the_frameworks_fixed_text():
    model = scripted_model([text_turn("I think it is 5."), tool_calls(("submit_answer", GOOD))])
    stepped_requests = []

    async def step():
        async with build_agent().iter("Q", model=model) as run:
            async for node in run:
                if type(node).__name__ == "ModelRequestNode":
                    stepped_requests.append([(type(part).__name__, part.content) for part in node.request.parts])

    asyncio.run(step())
    assert stepped_requests[1] == [("RetryFeedbackPart", "Please include your response in a tool call.")]
    assert model.requests[1] == [
        ("UserPromptPart", None, None, "<system>Please include your response in a tool call.</system>")]


def test_tc028_stepping_shows_each_reply_and_each_request_with_the_usage_so_far():
    model = scripted_model([tool_calls(("run_sql", SQL)), tool_calls(("submit_answer", GOOD))])
    nodes, replies, requests = [], [], []

    async def step():
        async with build_agent().iter("Q", model=model, usage_limits=UsageLimits(request_limit=8)) as run:
            async for node in run:
                nodes.append(type(node).__name__)
                if type(node).__name__ == "CallToolsNode":
                    called = [(part.tool_name, part.args) for part in node.model_response.parts]
                    replies.append((called, run.usage.requests))
                    assert isinstance(run.usage.input_tokens, int) and isinstance(run.usage.output_tokens, int)
                if type(node).__name__ == "ModelRequestNode":
                    requests.append([type(part).__name__ for part in node.request.parts])
            return run.result.output

    assert asyncio.run(step()) == GOOD
    assert nodes == ["UserPromptNode", "ModelRequestNode", "CallToolsNode", "ModelRequestNode", "CallToolsNode", "End"]
    assert replies == [([("run_sql", SQL)], 1), ([("submit_answer", GOOD)], 2)]
    assert requests[1] == ["ToolReturnPart"]


def stepped(agent, model, stop_at_reply=None):
    async def step():
        async with agent.iter("Q", model=model) as run:
            async for node in run:
                if stop_at_reply is not None and type(node).__name__ == "CallToolsNode":
                    raise stop_at_reply
            return run.result.output
    return asyncio.run(step())


def test_tc029_an_exception_of_our_own_leaves_the_run_unchanged_from_all_three_places():
    stop = Stop("stopped")

    def raise_stop(*anything):
        raise stop

    from_tool = (build_agent(raise_stop), [tool_calls(("list_tables", {}))] * 3, None)
    from_validator = (build_agent(validator=raise_stop), [tool_calls(("submit_answer", GOOD))] * 3, None)
    from_loop_body = (build_agent(), [tool_calls(("list_tables", {}))] * 3, stop)
    for agent, turns, stop_at_reply in (from_tool, from_validator, from_loop_body):
        model = scripted_model(turns)
        with pytest.raises(Stop) as caught:
            stepped(agent, model, stop_at_reply)
        assert caught.value is stop
        assert len(model.requests) == 1


def test_tc030_malformed_tool_arguments_beside_a_valid_finish_drop_the_finish():
    model = scripted_model([tool_calls(("run_sql", "{bad"), ("submit_answer", GOOD)),
                            tool_calls(("cannot_answer", DECLINE))])
    result = build_agent().run_sync("Q", model=model)
    assert result.output == DECLINE
    assert len(model.requests) == 2
    assert RETRY_WINS_NOTE in [content for _, _, _, content in model.requests[1]]


NOT_OBJECTS = ["[]", "[1,2]", '"x"', "1", "null", [1]]


def recording_agent(reached: list) -> Agent:
    def record(name, arguments):
        reached.append((name, arguments))
        return "ok"

    def gate(ctx, output):
        reached.append((ctx.tool_name, output))
        return output

    return build_agent(record, validator=gate, retries={"tools": 9, "output": 9})


@pytest.mark.parametrize("arguments", NOT_OBJECTS)
def test_tc031_data_tool_arguments_that_are_not_an_object_make_the_framework_raise_out_of_the_run(arguments):
    reached = []
    model = scripted_model([tool_calls(("run_sql", arguments)), tool_calls(("submit_answer", GOOD))])
    # 2.81.0 raises a TypeError, except for JSON null, which trips an assert of the framework's own
    # (tool_manager.py, `validated.validated_args is not None`).
    raised = AssertionError if arguments == "null" else TypeError
    with pytest.raises(raised):
        recording_agent(reached).run_sync("Q", model=model)
    assert reached == []
    # Asked once: the error is the framework's, not the scripted model running out of turns.
    assert len(model.requests) == 1


@pytest.mark.parametrize("arguments", NOT_OBJECTS)
def test_tc031_finishing_arguments_that_are_not_an_object_are_sent_back_without_our_validator(arguments):
    reached = []
    model = scripted_model([tool_calls(("submit_answer", arguments)), tool_calls(("submit_answer", GOOD))])
    assert recording_agent(reached).run_sync("Q", model=model).output == GOOD
    assert reached == [("submit_answer", GOOD)]
    [(kind, tool, outcome, content)] = model.requests[1]
    assert (kind, tool, outcome) == ("ToolReturnPart", "submit_answer", "retried")
    # The framework words it by how the arguments came: JSON text, or a Python value.
    wording = "Input should be an object" if isinstance(arguments, str) else "Input should be a valid dictionary"
    assert wording in str(content)


@pytest.mark.parametrize("arguments", [None, ""])
def test_tc031_no_arguments_and_empty_text_reach_a_data_tool_as_an_empty_object(arguments):
    reached = []
    model = scripted_model([tool_calls(("list_tables", arguments)), tool_calls(("submit_answer", GOOD))])
    recording_agent(reached).run_sync("Q", model=model)
    assert reached[0] == ("list_tables", {})


@pytest.mark.parametrize("arguments", [None, ""])
def test_tc031_no_arguments_and_empty_text_reach_the_output_validator_as_an_empty_object(arguments):
    reached = []
    model = scripted_model([tool_calls(("submit_answer", arguments)), tool_calls(("submit_answer", GOOD))])
    recording_agent(reached).run_sync("Q", model=model)
    assert reached[0] == ("submit_answer", {})


def test_tc031_arguments_that_are_not_json_are_sent_back_by_the_framework():
    reached = []

    def record(*anything):
        reached.append(anything)
        return "ok"

    model = scripted_model([tool_calls(("run_sql", "{bad")), tool_calls(("submit_answer", GOOD))])
    assert build_agent(record).run_sync("Q", model=model).output == GOOD
    assert reached == []
    assert len(model.requests) == 2


def test_tc038_no_test_can_make_a_model_request(monkeypatch):
    import pydantic_ai.models

    sdk_calls = []

    async def spy(*args, **kwargs):
        sdk_calls.append(kwargs)
        raise AssertionError("an SDK request method was reached")

    monkeypatch.setattr(openai.resources.chat.completions.AsyncCompletions, "create", spy)
    assert pydantic_ai.models.ALLOW_MODEL_REQUESTS is False
    client = openai.AsyncOpenAI(base_url="http://localhost:9/v1", api_key="made-up-key", max_retries=0)
    real = OpenAIChatModel("some-model", provider=OpenAIProvider(openai_client=client))
    with pytest.raises(RuntimeError, match="Model requests are not allowed"):
        build_agent().run_sync("Q", model=real)
    assert sdk_calls == []
