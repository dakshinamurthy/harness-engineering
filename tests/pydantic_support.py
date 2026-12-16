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


def http_error(status: int, body="busy", category=None):
    """The framework's error for a 4xx or 5xx reply, optionally also of one of its error categories."""
    from pydantic_ai.exceptions import ModelHTTPError

    return ModelHTTPError.for_category(category, status_code=status, model_name="m", body=body)


def connection_error(text: str = "Connection error."):
    """The framework's error for a provider that could not be reached."""
    from pydantic_ai.exceptions import ModelConnectionError

    return ModelConnectionError("m", text)


def configure(config_file, profile: str = "", **limits):
    """Rewrite a test project's harness.toml with these [limits] and, when given, these profile lines."""
    profile = profile or 'provider = "openai_compatible"\nmodel = "m"\napi_key = "sk-test-SECRET"\n'
    limit_lines = "".join(f"{name} = {value}\n" for name, value in limits.items())
    config_file.write_text(f'default_model = "local"\n[lake]\nroot = "lake"\n[limits]\n{limit_lines}'
                           f"[models.local]\n{profile}")
    return config_file


def as_session(turns: list):
    """Neutral turns, each a list of (tool name, arguments), as the first version's scripted session (D-18)."""
    from harness.models import ModelTurn, ToolCall
    from tests.test_loop import ScriptedSession

    return ScriptedSession([
        ModelTurn("", [ToolCall(f"c{index}-{name}", name, arguments) for name, arguments in turn], "tool_use")
        for index, turn in enumerate(turns)])


def as_function_model(turns: list) -> FunctionModel:
    """The same neutral turns as the second version's scripted model (D-18)."""
    return scripted_model([tool_calls(*turn) for turn in turns])


def model_by_question(scripts: dict) -> FunctionModel:
    """A model for an eval: `scripts` maps a question's text to its turns, replayed for every run of it.

    It keeps no state, so repeats and any order of questions work: the turn is picked by counting the
    replies already in the conversation. A turn that is an Exception is raised.
    """
    def reply(messages, info):
        question = messages[0].parts[-1].content
        turn = scripts[question][sum(isinstance(message, ModelResponse) for message in messages)]
        if isinstance(turn, Exception):
            raise turn
        return ModelResponse(parts=list(turn))

    return FunctionModel(reply)


def run_command(monkeypatch, *arguments) -> int:
    """Run `python -m pydantic_agent <arguments>` in this process and return its exit code (plan P-2).

    The real `pydantic_agent/__main__.py` runs, and a model replaced in `pydantic_agent.app` stays replaced,
    which a subprocess could not offer.
    """
    import runpy

    monkeypatch.setattr("sys.argv", ["pydantic_agent", *(str(argument) for argument in arguments)])
    try:
        runpy.run_module("pydantic_agent", run_name="__main__")
    except SystemExit as stop:
        return stop.code
    raise AssertionError("python -m pydantic_agent returned without an exit code")
