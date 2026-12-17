"""The six tools as PydanticAI sees them: four data tools through the harness's Toolbox, two finishing tools
through the harness's answer gate, and the state of one run that both write to (design D-5, D-6, D-7)."""

from dataclasses import dataclass, field

from pydantic_ai import Agent, ModelRetry, RunContext, StructuredDict, Tool, ToolOutput
from pydantic_ai.exceptions import ToolFailed

from harness import answer_gate
from harness.compare_read import clean
from harness.config import Limits, ModelProfile
from harness.loop import ALREADY_ACCEPTED, RunResult
from harness.tools import CANNOT_ANSWER, SUBMIT_ANSWER, TOOL_SPECS, Toolbox
from harness.trace import Trace
from pydantic_agent.models import NOT_AN_OBJECT

FINISHING_TOOLS = (SUBMIT_ANSWER, CANNOT_ANSWER)
NOT_AN_OBJECT_REPLY = "Arguments must be a JSON object."
SUMMARY_WIDTH = 80


class RunStopped(Exception):
    """One of the harness's limits was reached: run.py ends the run as failed with `reason` (D-9, D-16).

    It lives here, not in run.py, because the tools raise it and run.py already imports this module.
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class RunState:
    """One run's counters and its pending answer, shared by the tools, the gate and the stepping loop (D-8)."""
    toolbox: Toolbox
    limits: Limits
    trace: Trace
    # For the wording and key removal of the failure reasons (D-16; plan P-6).
    profile: ModelProfile
    result: RunResult = field(default_factory=lambda: RunResult(status="failed"))
    finish_attempts: int = 0
    nudges: int = 0
    # (status, answer) once the gate accepted a finish. It is not the run's answer until the framework ends
    # the run with it: the framework may drop it and ask the model again (D-7, security F-2).
    pending: tuple = ()
    # Ids of the tool calls our own code answered in the newest reply, so the stepping loop can tell the
    # ones the framework sent back itself and count them (D-11). run.py empties it after each reply.
    handled_calls: set = field(default_factory=set)


def build_agent(system_prompt: str) -> Agent:
    """The agent: the harness's prompt, tool names, descriptions and schemas, and nothing else switched on.

    No toolsets, capabilities, instrumentation or parallel mode, and `end_strategy` stays 'graceful'
    (security review, implementation constraints). The framework's budgets are raised per run in run.py (D-8).
    """
    spec = {tool["name"]: tool for tool in TOOL_SPECS}
    outputs = [ToolOutput(StructuredDict(spec[name]["input_schema"]), name=name, description=spec[name]["description"])
               for name in FINISHING_TOOLS]
    data_tools = [_data_tool(tool) for tool in TOOL_SPECS if tool["name"] not in FINISHING_TOOLS]
    agent = Agent(output_type=outputs, instructions=system_prompt, deps_type=RunState, tools=data_tools)
    agent.output_validator(_gate)
    return agent


def _data_tool(spec: dict) -> Tool:
    name = spec["name"]

    # async and sequential: every DuckDB call stays on one thread, in the order the model gave (D-5).
    async def call(ctx: RunContext[RunState], **arguments) -> str:
        return call_data_tool(ctx.deps, ctx.tool_call_id, name, arguments)

    return Tool.from_schema(function=call, name=name, description=spec["description"],
                            json_schema=spec["input_schema"], takes_ctx=True, sequential=True)


def call_data_tool(state: RunState, call_id: str, name: str, arguments: dict) -> str:
    """Run one data tool call through the Toolbox; a failure is raised as ToolFailed with the harness's text (D-6)."""
    state.handled_calls.add(call_id)
    # As in the first version: after an accepted cannot_answer nothing else in the turn is processed (D-7).
    if state.pending and state.pending[0] == CANNOT_ANSWER:
        return ALREADY_ACCEPTED
    state.result.tool_calls += 1
    if arguments == {NOT_AN_OBJECT: True}:
        raise _failed_call(state, name, arguments, NOT_AN_OBJECT_REPLY)
    try:
        outcome = state.toolbox.call(name, arguments)
    except Exception as error:  # noqa: BLE001 - security F-3: any JSON type can arrive in any field
        # Not swallowed: it is traced, counted and sent to the model. Only the type and 80 cleaned characters.
        reply = f"{name} failed: {type(error).__name__}: {clean(str(error), SUMMARY_WIDTH)}"
        raise _failed_call(state, name, arguments, reply) from None
    state.result.warnings += list(outcome.warnings)
    if outcome.is_error:
        raise _failed_call(state, name, arguments, outcome.content)
    summary = f"{name}: ok"
    if outcome.warnings:
        summary += f" ({len(outcome.warnings)} warning(s): {clean(outcome.warnings[0], 70)})"
    state.trace.event("tool_result", summary, name=name, input=arguments, output=outcome.content, is_error=False)
    return outcome.content


def _failed_call(state: RunState, name: str, arguments: dict, reply: str) -> ToolFailed:
    """Trace and count one failed data tool call; returns what to raise so the model gets `reply` unchanged."""
    state.trace.event("tool_result", f"{name}: ERROR {clean(reply, SUMMARY_WIDTH)}",
                      name=name, input=arguments, output=reply, is_error=True)
    count_failed_call(state)
    return ToolFailed(reply)


def count_failed_call(state: RunState) -> None:
    """One more failed tool call, ours or framework-made; at `max_tool_errors` the run stops (D-8, D-11)."""
    state.result.tool_errors += 1
    if state.result.tool_errors >= state.limits.max_tool_errors:
        # The first version's words (harness/loop.py, _count_error): `compare` groups failures by them.
        raise RunStopped(f"{state.result.tool_errors} failed tool calls; stopping.")


def _gate(ctx: RunContext[RunState], output):
    """The output validator: the harness's gate decides; an accepted answer is only held as pending (D-7)."""
    state = ctx.deps
    state.handled_calls.add(ctx.tool_call_id)
    state.result.tool_calls += 1
    state.finish_attempts += 1
    problem, figures = finish_problem(state, ctx.tool_name, output)
    if problem:
        state.result.rejected_answers += 1
        if figures:
            state.result.text_rejections += 1
        state.trace.event("answer_rejected", problem, answer=output)
        if state.finish_attempts >= state.limits.max_submit_attempts:
            # The first version's words (harness/loop.py, _rejected), counted by us and not by the framework (D-8).
            raise RunStopped(f"Answer rejected {state.finish_attempts} times. Last reason: {problem}")
        raise ModelRetry(f"Answer rejected: {problem}")
    as_of = state.toolbox.as_of.isoformat()
    if ctx.tool_name == CANNOT_ANSWER:
        state.pending = (CANNOT_ANSWER, output)
        state.trace.event("cannot_answer_accepted", output["reason_category"], answer=output,
                          reason_category=output["reason_category"], as_of=as_of)
        return output
    state.pending = ("answered", output)
    state.trace.event("answer_accepted", f"headline {output['headline_value']}", answer=output, as_of=as_of)
    return output


def finish_problem(state: RunState, tool_name: str, answer) -> tuple:
    """What the gate says about a finishing call, and the figures it names: ("", []) when it is accepted."""
    # Checked before the gate reads anything: only an object has fields to read (security F-3).
    if not isinstance(answer, dict):
        return NOT_AN_OBJECT_REPLY, []
    queries = state.toolbox.queries
    if tool_name == CANNOT_ANSWER:
        return answer_gate.decline_problem(answer, queries)
    # One problem of form is reported alone; the evidence checks run only on a well-formed answer.
    problem = answer_gate.form_problem(answer, queries)
    if problem:
        return problem, []
    return answer_gate.evidence_problem(answer, [queries[query_id] for query_id in answer["evidence_query_ids"]])
