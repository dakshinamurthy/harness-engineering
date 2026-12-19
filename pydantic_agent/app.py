"""Wires one question through the second version: curated file, metrics, tools, model, trace, PydanticAI run."""

from datetime import date

from harness.app import AgentVersion, stamped, stamped_decline
from harness.config import Config, ModelProfile, public_profile
from harness.lake import curated_file
from harness.loop import RunResult, system_prompt
from harness.metrics import load_metrics
from harness.model_retry import Waited
from harness.sql_runner import connect
from harness.tools import CANNOT_ANSWER, Toolbox
from harness.trace import Trace
from pydantic_agent.models import open_model
from pydantic_agent.run import run_agent
from pydantic_agent.tools import RunState, build_agent


# limit: five parameters; the same signature as harness.app.ask, so the eval run and the command line
# take either version (technical-design.md, Backend table; D-3).
def ask(config: Config, question: str, echo: bool = True, trace_label: str = "", as_of: date | None = None) -> tuple:
    """Answer one question from the curated file as of `as_of` (default: the newest). Returns (RunResult, trace path).

    The same order of setup as the first version: LakeError and ConfigError are raised before any trace,
    connection or model exists, and the connection is closed however the run ends.
    """
    path, as_of = curated_file(config.lake_root or config.root / "data" / "lake", as_of)
    metrics = load_metrics(config.root / "metrics.toml")
    trace = Trace(config.root / "runs", question, echo=echo, label=trace_label)
    trace.event("run_start", f"{config.model.name} ({config.model.provider}: {config.model.model})",
                question=question, model=public_profile(config.model), limits=config.limits.__dict__,
                as_of=as_of.isoformat())
    _note_ignored_settings(config.model, trace)
    con = connect(path)
    try:
        toolbox = Toolbox(con, config.limits, metrics, as_of)
        state = RunState(toolbox, config.limits, trace, config.model)
        model = open_model(config.model, config.limits, trace, Waited())
        result: RunResult = run_agent(build_agent(system_prompt(metrics, as_of)), model, state, question)
    finally:
        con.close()
    if result.status == "answered":
        result.answer = stamped(result.answer, toolbox)
    elif result.status == CANNOT_ANSWER:
        result.answer = stamped_decline(result.answer, toolbox)
    return result, trace.path


def _note_ignored_settings(profile: ModelProfile, trace: Trace) -> None:
    """One trace event naming the profile settings this version does not use (D-15).

    An event with a summary, not a print: it shows in `ask` and is silent in an eval (plan P-7).
    """
    ignored = []
    if profile.recover_text_tool_calls:
        ignored.append("recover_text_tool_calls")
    if profile.fallbacks:
        ignored.append("fallbacks")
    if ignored:
        trace.event("setting_ignored", f"{', '.join(ignored)}: set in the profile, not used by pydantic_agent",
                    settings=ignored)


PYDANTIC_AGENT = AgentVersion("pydantic_agent", ask, explains_rows=True)
