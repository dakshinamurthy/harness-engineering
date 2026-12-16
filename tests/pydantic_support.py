"""Shared pieces for the second version's tests: no real request, a scripted model, and turn builders.

Every test of `pydantic_agent` imports this module, which is what keeps the whole suite from calling a
model: `tests/conftest.py` cannot be edited (spec N-2), so the switch lives here (plan P-3).
"""

import pydantic_ai.models
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

# A real model class now refuses to run before any request is made (design D-18, TC-038).
pydantic_ai.models.ALLOW_MODEL_REQUESTS = False


def tool_calls(*calls) -> list:
    """One model turn of tool calls, each given as (tool name, arguments)."""
    return [ToolCallPart(name, arguments) for name, arguments in calls]


def text_turn(words: str) -> list:
    """One model turn that is only text, with no tool call."""
    return [TextPart(words)]


def raising_turn(error: Exception) -> Exception:
    """One model turn that fails: the scripted model raises this error in place of a reply."""
    return error


def scripted_model(turns: list) -> FunctionModel:
    """A model that replies with each turn in order.

    `requests` holds, for each request it got, the parts of the newest message as
    (part type, tool name, outcome, content). `offered` holds what it was told about tools each time.
    """
    remaining = list(turns)
    requests, offered = [], []

    def reply(messages, info):
        requests.append([_summary(part) for part in messages[-1].parts])
        offered.append(info)
        if not remaining:
            raise AssertionError("The scripted model was asked for more turns than the test wrote.")
        turn = remaining.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return ModelResponse(parts=list(turn))

    model = FunctionModel(reply)
    model.requests = requests
    model.offered = offered
    return model


def _summary(part) -> tuple:
    return (type(part).__name__, getattr(part, "tool_name", None), getattr(part, "outcome", None),
            getattr(part, "content", None))


def retried(model: FunctionModel):
    """What stands in for `open_model` in a test: the scripted model inside the real `RetryingModel`."""
    from pydantic_agent.models import RetryingModel

    return lambda profile, limits, trace, waited: RetryingModel(model, profile.api_key, limits, trace, waited)


def scripted_ask(monkeypatch, config_file, turns: list, **ask_arguments) -> tuple:
    """Run the second version's `ask` on a project folder with a scripted model in place of `open_model`.

    Returns (RunResult, the trace's events, the scripted model). Quiet unless `echo=True` is passed;
    the trace lands under the project's own `runs/`, so the caller's project must be a `tmp_path`.
    """
    import json

    from harness.config import load_config
    from pydantic_agent import app

    model = scripted_model(turns)
    monkeypatch.setattr("pydantic_agent.app.open_model", retried(model))
    question = ask_arguments.pop("question", "EMEA March?")
    result, path = app.ask(load_config(config_file), question, **{"echo": False, **ask_arguments})
    return result, [json.loads(line) for line in path.read_text().splitlines()], model
