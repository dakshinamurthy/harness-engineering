"""The agent loop: the model proposes, the harness decides.

Each turn the model may call tools. The harness runs them, counts errors,
and gates the final answer: an answer only counts once its headline number is
found in a query the harness itself ran. Budgets end runs that go nowhere.
"""

import time
from dataclasses import dataclass, field

from harness import checks
from harness.catalog import describe_catalog
from harness.config import Limits
from harness.model_retry import Waited, step_with_retries
from harness.models import ModelSession, ModelUnavailable, ToolCall, ToolResultMessage
from harness.tools import SUBMIT_ANSWER, Toolbox, argument_problem
from harness.trace import Trace

SYSTEM_PROMPT = """You are a data analyst agent working in a DuckDB warehouse.

How to work:
1. Use the business definitions below. For revenue, start from get_metric_definition('net_revenue') and wrap its SQL.
2. Look before you query: describe_table shows columns, grain and pitfalls.
3. Do aggregation and arithmetic (sums, differences, percent changes) in SQL, not in your head.
4. Read the warnings on every run_sql result and fix the query if one applies.
5. Finish by calling submit_answer. headline_value must be copied from a result of a query you cite.

{catalog}"""

NUDGE = "You stopped without calling submit_answer. Continue with tools, or call submit_answer with your evidence."


@dataclass
class RunResult:
    status: str  # "answered" or "failed"
    answer: dict = field(default_factory=dict)
    reason: str = ""
    steps: int = 0
    tool_calls: int = 0
    warnings: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    seconds: float = 0
    rejected_answers: int = 0
    tool_errors: int = 0
    recovered_tool_calls: int = 0
    model_retries: int = 0
    retry_wait_seconds: float = 0


def system_prompt() -> str:
    return SYSTEM_PROMPT.format(catalog=describe_catalog())


class AgentRun:
    def __init__(self, session: ModelSession, toolbox: Toolbox, limits: Limits, trace: Trace):
        self.session, self.toolbox, self.limits, self.trace = session, toolbox, limits, trace
        self.result = RunResult(status="failed")
        self.submit_attempts = 0
        self.nudges = 0
        self.waited = Waited()

    def run(self) -> RunResult:
        while self.result.steps < self.limits.max_steps:
            self.result.steps += 1
            try:
                turn = step_with_retries(self.session, self.limits, self.trace, self.waited)
            except ModelUnavailable as error:
                return self._fail(str(error))
            self._record_turn(turn)
            if turn.stop == "refusal":
                return self._fail("The model declined the request.")
            if not turn.tool_calls:
                if self._nudge_or_fail():
                    return self.result
                continue
            messages = [self._handle(call) for call in turn.tool_calls]
            if self.result.status == "answered" or self.result.reason:
                return self.result
            self.session.add_tool_results(messages)
        return self._fail(f"Step budget of {self.limits.max_steps} used up without an accepted answer.")

    def _record_turn(self, turn) -> None:
        for key, value in turn.usage.items():
            self.result.usage[key] = self.result.usage.get(key, 0) + value
        names = ", ".join(call.name for call in turn.tool_calls) or "no tool calls"
        if turn.recovered_from_text:
            self.result.recovered_tool_calls += len(turn.tool_calls)
            names += " (recovered from text)"
        self.trace.event("model_turn", f"step {self.result.steps}: {names}",
                         text=turn.text, stop=turn.stop, usage=turn.usage,
                         recovered_from_text=turn.recovered_from_text,
                         tool_calls=[{"name": c.name, "input": c.input} for c in turn.tool_calls])

    def _nudge_or_fail(self) -> bool:
        self.nudges += 1
        if self.nudges > 2:
            self._fail("The model kept stopping without submitting an answer.")
            return True
        self.trace.event("nudge", "model stopped early; asked it to continue or submit")
        self.session.add_user_note(NUDGE)
        return False

    def _handle(self, call: ToolCall) -> ToolResultMessage:
        self.result.tool_calls += 1
        if call.parse_error:
            return self._tool_error(call, call.parse_error)
        if call.name == SUBMIT_ANSWER:
            return self._submit(call)
        outcome = self.toolbox.call(call.name, call.input)
        self.result.warnings += list(outcome.warnings)
        summary = f"{call.name}: {'ERROR ' + outcome.content[:80] if outcome.is_error else 'ok'}"
        if outcome.warnings:
            summary += f" ({len(outcome.warnings)} warning(s): {outcome.warnings[0][:70]})"
        self.trace.event("tool_result", summary, name=call.name, input=call.input,
                         output=outcome.content, is_error=outcome.is_error)
        if outcome.is_error:
            self._count_error()
        return ToolResultMessage(call.id, outcome.content, outcome.is_error)

    def _tool_error(self, call: ToolCall, message: str) -> ToolResultMessage:
        self.trace.event("tool_result", f"{call.name}: ERROR {message[:80]}", name=call.name, is_error=True)
        self._count_error()
        return ToolResultMessage(call.id, message, True)

    def _count_error(self) -> None:
        self.result.tool_errors += 1
        if self.result.tool_errors >= self.limits.max_tool_errors:
            self._fail(f"{self.result.tool_errors} failed tool calls; stopping.")

    def _submit(self, call: ToolCall) -> ToolResultMessage:
        self.submit_attempts += 1
        problem = (argument_problem(SUBMIT_ANSWER, call.input) or _headline_problem(call.input)
                   or self._evidence_problem(call.input))
        if not problem:
            self.result.status, self.result.answer = "answered", call.input
            self.trace.event("answer_accepted", f"headline {call.input['headline_value']}", answer=call.input)
            return ToolResultMessage(call.id, "Answer accepted.")
        self.result.rejected_answers += 1
        self.trace.event("answer_rejected", problem, answer=call.input)
        if self.submit_attempts >= self.limits.max_submit_attempts:
            self._fail(f"Answer rejected {self.submit_attempts} times. Last reason: {problem}")
        return ToolResultMessage(call.id, f"Answer rejected: {problem}", True)

    def _evidence_problem(self, answer: dict) -> str:
        cited = answer["evidence_query_ids"]
        unknown = [query_id for query_id in cited if query_id not in self.toolbox.queries]
        if not cited or unknown:
            return f"Cite query ids from successful run_sql calls; unknown or missing: {unknown or 'none cited'}."
        results = [self.toolbox.queries[query_id] for query_id in cited]
        if not checks.find_evidence(float(answer["headline_value"]), results):
            return (f"headline_value {answer['headline_value']} does not appear in the results of {cited}. "
                    "Compute it in SQL and cite that query.")
        return ""

    def _fail(self, reason: str) -> RunResult:
        self.result.status, self.result.reason = "failed", reason
        self.trace.event("run_failed", reason)
        return self.result


def _headline_problem(answer: dict) -> str:
    value = answer["headline_value"]
    # The schema says number, but only Claude's strict mode enforces it; a local model may send "399,971.56".
    # bool is an int in Python and is not a headline number, as in checks.numbers_in.
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return ""
    return f"headline_value must be a number, not text or another type; got {value!r:.80}."


def run_agent(session: ModelSession, toolbox: Toolbox, limits: Limits, trace: Trace) -> RunResult:
    started = time.monotonic()
    agent_run = AgentRun(session, toolbox, limits, trace)
    result = agent_run.run()
    result.seconds = time.monotonic() - started
    result.model_retries, result.retry_wait_seconds = agent_run.waited.retries, agent_run.waited.seconds
    trace.event("run_end", f"{result.status} after {result.steps} step(s), {result.tool_calls} tool call(s)",
                status=result.status, reason=result.reason, usage=result.usage)
    return result
