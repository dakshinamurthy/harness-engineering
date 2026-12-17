"""The agent loop: the model proposes, the harness decides.

Each turn the model may call tools. The harness runs them, counts errors,
and gates the final answer: an answer only counts once its headline number and
every figure in its text are found in a query the harness itself ran (the headline
check and the text check). Budgets end runs that go nowhere.
"""

import time
from datetime import date
from dataclasses import dataclass, field

from harness import answer_gate
from harness.catalog import describe_tables
from harness.config import Limits
from harness.metrics import Metric, describe_metrics
from harness.model_retry import Waited, step_with_retries
from harness.models import ModelSession, ModelUnavailable, ToolCall, ToolResultMessage
from harness.tools import CANNOT_ANSWER, SUBMIT_ANSWER, Toolbox
from harness.trace import Trace

# The text of .sdlc/cant-tell-answers/prompt.md (D-10); tests/test_loop.py pins it to that file.
SYSTEM_PROMPT = """You are a data analyst agent. The data is the business as of {as_of}: rows that arrived later are not in it.

How to work:
1. For any figure a metric below covers, call query_metric. The harness writes the SQL; do not rewrite a metric in SQL.
2. Use compare: "previous" for a change between periods and share_of_total for a share, rather than doing arithmetic yourself.
3. Only when no metric fits (an unlisted slice, a question no metric answers) use run_sql on the tables below. Say in a caveat what you defined yourself.
4. If a request is refused, read the error: it names what is allowed.
5. Finish by calling submit_answer or cannot_answer. For submit_answer, headline_value must be copied from a result of a query you cite.
6. Every other figure in answer or caveats must come from a cited query; rounding within 5% is fine. The harness adds the as-of date to your answer.
7. If the data cannot answer the question (it is not in these tables; it is about dates outside the data, which includes dates for which no data has arrived yet; or it is not a question about this business's data), call cannot_answer and say why. Never report 0 or an estimate in place of missing data.
8. Amounts are in the data's single currency. Report figures without a currency symbol.

Metrics:
{metrics}

Tables:
{tables}"""

NUDGE = ("You stopped without finishing. Continue with tools, or finish with submit_answer (with your evidence) "
         "or cannot_answer.")
ALREADY_ACCEPTED = "An answer was already accepted."


@dataclass
class RunResult:
    status: str  # "answered", "cannot_answer" or "failed"
    answer: dict = field(default_factory=dict)
    reason: str = ""
    steps: int = 0
    tool_calls: int = 0
    warnings: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    seconds: float = 0
    rejected_answers: int = 0
    text_rejections: int = 0  # the rejected answers whose reason named a figure
    tool_errors: int = 0
    recovered_tool_calls: int = 0
    model_retries: int = 0
    retry_wait_seconds: float = 0


def system_prompt(metrics: dict[str, Metric], as_of: date) -> str:
    return SYSTEM_PROMPT.format(as_of=as_of.isoformat(), metrics=describe_metrics(metrics), tables=describe_tables())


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
            if self.result.status in ("answered", CANNOT_ANSWER) or self.result.reason:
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
        if self._already_accepted(call):
            return ToolResultMessage(call.id, ALREADY_ACCEPTED)
        self.result.tool_calls += 1
        if call.parse_error:
            return self._tool_error(call, call.parse_error)
        if call.name == SUBMIT_ANSWER:
            return self._submit(call)
        if call.name == CANNOT_ANSWER:
            return self._decline(call)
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

    def _already_accepted(self, call: ToolCall) -> bool:
        """After an accepted cannot_answer nothing else in the turn is processed, so the accepted answer cannot be
        replaced or turned into a failure; after an accepted submit_answer only a cannot_answer is skipped, which
        keeps what submit_answer runs do today (cant-tell-answers D-9, security review F-6)."""
        status = self.result.status
        return status == CANNOT_ANSWER or (status == "answered" and call.name == CANNOT_ANSWER)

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
        # One problem of form is reported alone; the evidence checks run only on a well-formed answer.
        problem = answer_gate.form_problem(call.input, self.toolbox.queries)
        figures = []
        if not problem:
            problem, figures = answer_gate.evidence_problem(call.input, self._cited_results(call.input))
        if not problem:
            self.result.status, self.result.answer = "answered", call.input
            self.trace.event("answer_accepted", f"headline {call.input['headline_value']}",
                             answer=call.input, as_of=self.toolbox.as_of.isoformat())
            return ToolResultMessage(call.id, "Answer accepted.")
        return self._rejected(call, problem, named_a_figure=bool(figures))

    def _decline(self, call: ToolCall) -> ToolResultMessage:
        self.submit_attempts += 1
        problem, figures = answer_gate.decline_problem(call.input, self.toolbox.queries)
        if problem:
            return self._rejected(call, problem, named_a_figure=bool(figures))
        self.result.status, self.result.answer = CANNOT_ANSWER, call.input
        self.trace.event("cannot_answer_accepted", call.input["reason_category"], answer=call.input,
                         reason_category=call.input["reason_category"], as_of=self.toolbox.as_of.isoformat())
        return ToolResultMessage(call.id, "Answer accepted.")

    def _rejected(self, call: ToolCall, problem: str, named_a_figure: bool) -> ToolResultMessage:
        self.result.rejected_answers += 1
        if named_a_figure:
            self.result.text_rejections += 1
        self.trace.event("answer_rejected", problem, answer=call.input)
        if self.submit_attempts >= self.limits.max_submit_attempts:
            self._fail(f"Answer rejected {self.submit_attempts} times. Last reason: {problem}")
        return ToolResultMessage(call.id, f"Answer rejected: {problem}", True)

    def _cited_results(self, answer: dict) -> list:
        return [self.toolbox.queries[query_id] for query_id in answer["evidence_query_ids"]]

    def _fail(self, reason: str) -> RunResult:
        self.result.status, self.result.reason = "failed", reason
        self.trace.event("run_failed", reason)
        return self.result


def run_agent(session: ModelSession, toolbox: Toolbox, limits: Limits, trace: Trace) -> RunResult:
    started = time.monotonic()
    agent_run = AgentRun(session, toolbox, limits, trace)
    result = agent_run.run()
    result.seconds = time.monotonic() - started
    result.model_retries, result.retry_wait_seconds = agent_run.waited.retries, agent_run.waited.seconds
    trace.event("run_end", f"{result.status} after {result.steps} step(s), {result.tool_calls} tool call(s)",
                status=result.status, reason=result.reason, usage=result.usage)
    return result
