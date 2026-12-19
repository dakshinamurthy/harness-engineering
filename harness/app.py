"""Wires one question through the harness: curated file, metrics, tools, model, trace, loop."""

from dataclasses import dataclass
from datetime import date
from typing import Callable

from harness.config import Config, public_profile
from harness.lake import curated_file
from harness.loop import RunResult, run_agent, system_prompt
from harness.metrics import load_metrics
from harness.models import open_session
from harness.sql_runner import connect
from harness.tools import CANNOT_ANSWER, TOOL_SPECS, Toolbox
from harness.trace import Trace

# D-7: added when every cited query is the agent's own SQL.
FREE_SQL_CAVEAT = "This answer uses the agent's own SQL, not a defined metric."


# limit: five parameters; the design adds as_of to ask's existing four (technical-design.md, Backend table).
def ask(config: Config, question: str, echo: bool = True, trace_label: str = "", as_of: date | None = None) -> tuple:
    """Answer one question from the curated file as of `as_of` (default: the newest). Returns (RunResult, trace path).

    LakeError (no curated file) and ConfigError (bad metrics.toml) are raised before any trace,
    connection or model session exists (D-5, E2E-002, E2E-005).
    """
    path, as_of = curated_file(config.lake_root or config.root / "data" / "lake", as_of)
    metrics = load_metrics(config.root / "metrics.toml")
    trace = Trace(config.root / "runs", question, echo=echo, label=trace_label)
    trace.event("run_start", f"{config.model.name} ({config.model.provider}: {config.model.model})",
                question=question, model=public_profile(config.model), limits=config.limits.__dict__,
                as_of=as_of.isoformat())
    con = connect(path)
    try:
        session = open_session(config.model, system_prompt(metrics, as_of), TOOL_SPECS, question)
        toolbox = Toolbox(con, config.limits, metrics, as_of)
        result: RunResult = run_agent(session, toolbox, config.limits, trace)
    finally:
        con.close()
    if result.status == "answered":
        result.answer = stamped(result.answer, toolbox)
    elif result.status == CANNOT_ANSWER:
        result.answer = stamped_decline(result.answer, toolbox)
    return result, trace.path


@dataclass(frozen=True)
class AgentVersion:
    """One version of the agent: the name its command line and scorecards carry, and its `ask`.

    The eval run and the command line take one of these, so a second version reuses both
    (docs/adr/0004-a-second-agent-version-shares-the-gate-tools-and-evals.md; pydantic-agent design D-3).
    """
    name: str
    ask: Callable[..., tuple]
    # monitor D-12: whether `monitor` may ask this version to explain rows; only the PydanticAI version does (MA-1).
    explains_rows: bool = False


HARNESS = AgentVersion("harness", ask)


def stamped_decline(answer: dict, toolbox: Toolbox) -> dict:
    """The accepted can't-tell answer with its as-of date on the explanation (cant-tell-answers D-12).

    No free-SQL caveat: it qualifies a figure, and a can't-tell answer reports none.
    """
    as_of = toolbox.as_of.isoformat()
    return {**answer, "explanation": f"{answer['explanation']} As of {as_of}.", "as_of": as_of}


def stamped(answer: dict, toolbox: Toolbox) -> dict:
    """The accepted answer with its as-of date, and the free-SQL caveat when no cited query is a metric (D-7).

    Added after acceptance, outside the loop, so the checks never see the harness's own text and
    the loop's tests keep pinning the answer as the model sent it (plan amendment 2026-12-10).
    """
    as_of = toolbox.as_of.isoformat()
    result = {**answer, "answer": f"{answer['answer']} As of {as_of}.", "as_of": as_of}
    if not set(answer["evidence_query_ids"]) & toolbox.metric_query_ids:
        result["caveats"] = [*answer["caveats"], FREE_SQL_CAVEAT]
    return result
