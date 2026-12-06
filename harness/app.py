"""Wires one question through the harness: connection, tools, model, trace, loop."""

from harness.config import Config, public_profile
from harness.loop import RunResult, run_agent, system_prompt
from harness.models import open_session
from harness.sql_runner import connect
from harness.tools import TOOL_SPECS, Toolbox
from harness.trace import Trace


def ask(config: Config, question: str, echo: bool = True, trace_label: str = "") -> tuple:
    """Answer one question. Returns (RunResult, trace path)."""
    trace = Trace(config.root / "runs", question, echo=echo, label=trace_label)
    trace.event("run_start", f"{config.model.name} ({config.model.provider}: {config.model.model})",
                question=question, model=public_profile(config.model), limits=config.limits.__dict__)
    con = connect(config.warehouse_path)
    try:
        session = open_session(config.model, system_prompt(), TOOL_SPECS, question)
        result: RunResult = run_agent(session, Toolbox(con, config.limits), config.limits, trace)
    finally:
        con.close()
    return result, trace.path
