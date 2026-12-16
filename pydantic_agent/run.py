"""Steps one PydanticAI run node by node, writing the first version's trace events and filling its RunResult (D-11)."""

import asyncio
import json
import time

from pydantic_ai import Agent
from pydantic_ai.messages import TextPart, ToolCallPart
from pydantic_ai.usage import UsageLimits

from harness.compare_read import clean
from harness.loop import RunResult
from pydantic_agent.models import RetryingModel
from pydantic_agent.tools import SUMMARY_WIDTH, RunState


def run_agent(agent: Agent, model: RetryingModel, state: RunState, question: str) -> RunResult:
    started = time.monotonic()
    # One event loop per run: the tools are async only so the framework keeps them on this thread (D-5).
    asyncio.run(_step(agent, model, state, question))
    result = state.result
    result.seconds = time.monotonic() - started
    result.model_retries, result.retry_wait_seconds = model.waited.retries, model.waited.seconds
    state.trace.event("run_end", f"{result.status} after {result.steps} step(s), {result.tool_calls} tool call(s)",
                      status=result.status, reason=result.reason, usage=result.usage)
    return result


async def _step(agent: Agent, model: RetryingModel, state: RunState, question: str) -> None:
    steps = state.limits.max_steps
    # The framework's own budgets are set as high as the step budget, so only our counters and the
    # request limit can end a run (D-8).
    budgets = {"tools": steps, "output": steps}
    async with agent.iter(question, model=model, deps=state, retries=budgets,
                          usage_limits=UsageLimits(request_limit=steps)) as run:
        async for node in run:
            _count_usage(state.result, run.usage)
            _record_node(state, node)
        _accept_final_result(state, run.result)


def _record_node(state: RunState, node) -> None:
    if Agent.is_model_request_node(node):
        _record_request(state, node.request)
    if Agent.is_call_tools_node(node):
        _record_turn(state, node.model_response)


def _count_usage(result: RunResult, usage) -> None:
    result.steps = usage.requests
    result.usage = {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}


def _record_turn(state: RunState, response) -> None:
    """One model reply as a `model_turn` event with the first version's fields; never the reply object itself."""
    calls = [{"name": part.tool_name, "input": _as_object(part.args)}
             for part in response.parts if isinstance(part, ToolCallPart)]
    text = "".join(part.content for part in response.parts if isinstance(part, TextPart))
    names = ", ".join(clean(call["name"], SUMMARY_WIDTH) for call in calls) or "no tool calls"
    usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    state.trace.event("model_turn", f"step {state.result.steps}: {names}", text=text,
                      stop=response.finish_reason or "", usage=usage, recovered_from_text=False, tool_calls=calls)


def _as_object(arguments) -> dict:
    """Tool call arguments as the object the trace holds; {} when they are not one, as the first version writes."""
    if isinstance(arguments, dict):
        return arguments
    try:
        parsed = json.loads(arguments or "{}")
    except (TypeError, json.JSONDecodeError):
        # Not an error here: the framework sends such a call back and _record_request counts it.
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _record_request(state: RunState, request) -> None:
    """What the framework did with the last reply, seen in the request it is about to send."""
    if state.pending:
        # The gate accepted an answer but the framework is asking the model again, so it dropped it (D-7, D-15).
        state.trace.event("answer_superseded", "the framework dropped the accepted answer and asked again",
                          answer=state.pending[1])
        state.pending = ()
    for part in request.parts:
        sent_back_by_framework = (getattr(part, "outcome", None) == "retried"
                                  and part.tool_call_id not in state.handled_calls)
        if sent_back_by_framework:
            _count_framework_failure(state, part.tool_name)


def _count_framework_failure(state: RunState, tool_name: str) -> None:
    # An unknown tool or arguments that are not JSON never reach our tools. The framework's reply quotes
    # the model's text, so the trace holds only the name (D-11; security review, implementation constraints).
    name = clean(tool_name, SUMMARY_WIDTH)
    state.result.tool_calls += 1
    state.result.tool_errors += 1
    state.trace.event("tool_result", f"{name}: ERROR sent back by the framework (unknown tool or arguments not JSON)",
                      name=name, is_error=True)


def _accept_final_result(state: RunState, final) -> None:
    """Status and answer come from the framework's final result alone, and only if the gate accepted it (F-2)."""
    if final is None or not state.pending or state.pending[1] != final.output:
        raise RuntimeError("The framework ended the run with an answer the harness's gate did not accept.")
    state.result.status, state.result.answer = state.pending[0], final.output
