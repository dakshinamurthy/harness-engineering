# ADR 0004: A second agent version shares the gate, tools and evals

Date: 2026-12-16 · Status: Accepted · Feature: pydantic-agent (design D-2, D-3, D-4, D-8, D-17)

## Decision

`pydantic_agent/` is a second implementation of the agent, built on PydanticAI (`pydantic-ai-slim[openai,anthropic]==2.81.0`).
It owns only what the framework replaces: the step loop, model sessions, tool registration and retries.

Everything that reads data or judges an answer has one copy, in `harness/`, and both versions call it:
the `Toolbox`, the answer gate (moved out of the loop class into `harness/answer_gate.py`), the eval run and the command line.
`run_evals` and `main` take an `AgentVersion` (a name and an `ask` function); a scorecard records it as `setup.agent`.

The harness's limits (failed tool calls, rejected finishes, nudges, steps) are counted by our code in both versions,
not by the framework's retry budgets.

Nothing in `harness/` imports `pydantic_agent`.

## Why

The point of the second version is to compare a framework with a hand-written loop on the same task. That comparison
only means something if the tools, the gate and the grading are the same code, so a difference in results can come
from the loop alone. Copies would drift.

The framework counts failures per tool and mixes text-only replies with rejected finishes, which fits neither
`max_tool_errors` nor `max_submit_attempts` (probed 2026-12-16).

## Consequences

A change to the gate, a tool or the grading applies to both versions at once.
The first version now has two seams it did not need for itself: the gate module and the `AgentVersion` parameter.
The repo depends on a third-party agent framework; its banner and daily version check are switched off in
`pydantic_agent/__init__.py`.
Scorecards without `setup.agent` are from the first version.
