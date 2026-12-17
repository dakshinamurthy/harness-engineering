"""Steps one PydanticAI run node by node, writing the first version's trace events and filling its RunResult (D-11)."""

import asyncio
import json
import time

from pydantic_ai import Agent
from pydantic_ai.exceptions import (ContentFilterError, ModelAPIError, ModelAuthenticationError,
                                    ModelConnectionError, ModelHTTPError, UnexpectedModelBehavior,
                                    UsageLimitExceeded)
from pydantic_ai.messages import RetryFeedbackPart, TextPart, ToolCallPart
from pydantic_ai.usage import UsageLimits

from harness.compare_read import clean
from harness.config import without_credentials
from harness.loop import RunResult
from harness.model_retry import TEMPORARY_STATUSES
from harness.models import safe_error_text
from pydantic_agent.models import REASON_LIMIT, RetryingModel
from pydantic_agent.tools import SUMMARY_WIDTH, RunState, RunStopped, count_failed_call

ALLOWED_NUDGES = 2


def run_agent(agent: Agent, model: RetryingModel, state: RunState, question: str) -> RunResult:
    started = time.monotonic()
    reason = _failure_reason(agent, model, state, question)
    result = state.result
    # Not the framework's request count: that leaves out a request that failed (review finding 4).
    result.steps = model.asked
    if reason:
        # Written here, outside the handler that caught the error: an interrupt raised while tracing would
        # otherwise print the provider's raw error as its context (security F-1).
        result.status, result.answer, result.reason = "failed", {}, reason
        state.trace.event("run_failed", reason)
    result.seconds = time.monotonic() - started
    result.model_retries, result.retry_wait_seconds = model.waited.retries, model.waited.seconds
    state.trace.event("run_end", f"{result.status} after {result.steps} step(s), {result.tool_calls} tool call(s)",
                      status=result.status, reason=result.reason, usage=result.usage)
    return result


def _failure_reason(agent: Agent, model: RetryingModel, state: RunState, question: str) -> str:
    """Run to the end. "" when the framework ended with an accepted answer, else why the run failed (D-16).

    Anything not named here is a bug of ours and is raised, not turned into a failed run.
    """
    try:
        # One event loop per run: the tools are async only so the framework keeps them on this thread (D-5).
        asyncio.run(_step(agent, model, state, question))
    except RunStopped as stop:
        return stop.reason
    except UsageLimitExceeded:
        # Only the request limit is set (D-8), so this is the step budget; the framework's own text is not used.
        return f"Step budget of {state.limits.max_steps} used up without an accepted answer."
    except ContentFilterError:
        return "The model declined the request."
    except (ModelHTTPError, ModelConnectionError) as error:
        return _model_error_reason(error, state)
    except (ModelAPIError, UnexpectedModelBehavior) as error:
        # Also a model error that is neither a status nor a connection error, such as a request deadline:
        # left to raise, it would leave an eval's scorecard incomplete (D-16, last row).
        return "PydanticAI stopped the run: " + _detail(error, state)
    return ""


def _model_error_reason(error: ModelAPIError, state: RunState) -> str:
    """The first version's words for a provider that refused or could not be reached (D-16)."""
    anthropic = state.profile.provider == "anthropic"
    if anthropic and isinstance(error, ModelAuthenticationError):
        return "No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY."
    # Before the connection check: the framework's HTTP timeout error is of both kinds, and it has a status.
    if isinstance(error, ModelHTTPError):
        return _status_reason(error, state)
    if anthropic:
        return f"Can't reach the Anthropic API: {_detail(error, state)}"
    return f"Can't reach {without_credentials(state.profile.base_url)}. Is the local server running?"


def _status_reason(error: ModelHTTPError, state: RunState) -> str:
    prefix = "Anthropic API error" if state.profile.provider == "anthropic" else "Model server error"
    reason = f"{prefix} {error.status_code}: {_detail(error, state)}"
    retries = state.limits.max_model_retries
    # RetryingModel lets a temporary status out only once every retry is used (D-12), so the count is the
    # limit; worded as harness/model_retry.py words it.
    if error.status_code in TEMPORARY_STATUSES and retries:
        reason += " (after 1 retry)" if retries == 1 else f" (after {retries} retries)"
    return reason


def _detail(error, state: RunState) -> str:
    """A framework error's text, safe for a reason, a trace, a scorecard and the terminal (security F-1).

    `.message` only: str() and .body carry the provider's whole reply, which may echo the key.
    """
    return clean(safe_error_text(error.message, state.profile.api_key), REASON_LIMIT)


async def _step(agent: Agent, model: RetryingModel, state: RunState, question: str) -> None:
    steps = state.limits.max_steps
    # The framework's own budgets are set as high as the step budget, so only our counters and the
    # request limit can end a run (D-8).
    budgets = {"tools": steps, "output": steps}
    try:
        async with agent.iter(question, model=model, deps=state, retries=budgets,
                              usage_limits=UsageLimits(request_limit=steps)) as run:
            async for node in run:
                _count_usage(state.result, run.usage)
                _record_node(state, node)
            _accept_final_result(state, run.result)
    finally:
        # However the run ends, while this run's event loop is still open (see RetryingModel.close).
        await model.close()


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
        if isinstance(part, RetryFeedbackPart) and part.retry.cause == "no_output":
            _count_nudge(state)
        sent_back_by_framework = (getattr(part, "outcome", None) == "retried"
                                  and part.tool_call_id not in state.handled_calls)
        if sent_back_by_framework:
            _count_framework_failure(state, part.tool_name)
    # Tool call ids are unique only within one reply: a server may send `call_0` every turn, so the ids of
    # this reply must not hide a framework-made failure in a later one (review finding 1).
    state.handled_calls.clear()


def _count_nudge(state: RunState) -> None:
    # The reply had no tool call and the framework is sending its own fixed text; two are allowed and the
    # third fails the run, as in the first version (D-10).
    state.nudges += 1
    if state.nudges > ALLOWED_NUDGES:
        raise RunStopped("The model kept stopping without submitting an answer.")
    state.trace.event("nudge", "model stopped early; asked it to continue or submit")


def _count_framework_failure(state: RunState, tool_name: str) -> None:
    # An unknown tool or arguments that are not JSON never reach our tools. The framework's reply quotes
    # the model's text, so the trace holds only the name (D-11; security review, implementation constraints).
    name = clean(tool_name, SUMMARY_WIDTH)
    state.result.tool_calls += 1
    state.trace.event("tool_result", f"{name}: ERROR sent back by the framework (unknown tool or arguments not JSON)",
                      name=name, is_error=True)
    count_failed_call(state)


def _accept_final_result(state: RunState, final) -> None:
    """Status and answer come from the framework's final result alone, and only if the gate accepted it (F-2)."""
    if final is None or not state.pending or state.pending[1] != final.output:
        raise RuntimeError("The framework ended the run with an answer the harness's gate did not accept.")
    state.result.status, state.result.answer = state.pending[0], final.output
