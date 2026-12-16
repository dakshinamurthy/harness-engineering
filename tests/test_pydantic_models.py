"""Each profile opens a PydanticAI model we built ourselves, retried by the harness's rule (pydantic-agent T-002).

TC-020, TC-031 (wrapped half), TC-034 to TC-037, TC-SEC-04, TC-SEC-06.
"""

import importlib.metadata
import json
import re
from pathlib import Path

import anthropic
import openai
import pydantic_ai
import pytest
from pydantic_ai import Agent, ModelRetry, StructuredDict, Tool, ToolOutput
from pydantic_ai.exceptions import ModelHTTPError, ToolFailed
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel

import pydantic_agent
from harness.config import ConfigError, Limits, ModelProfile, load_config
from harness.model_retry import Waited
from harness.trace import Trace
from pydantic_agent.models import NOT_AN_OBJECT, RetryingModel, open_model
from tests.pydantic_support import raising_turn, scripted_model, tool_calls

REPO = Path(__file__).parent.parent
MADE_UP_KEY = "sk-test-SECRET"
ADDED_PACKAGES = ("pydantic-ai-slim", "pydantic-graph", "genai-prices", "griffelib", "logfire-api", "tiktoken",
                  "regex", "requests", "urllib3", "certifi", "charset-normalizer")
GOOD = {"done": 1}
LOCAL = ModelProfile(name="local", provider="openai_compatible", model="qwen2.5:14b", max_tokens=4096,
                     base_url="http://localhost:11434/v1", api_key=MADE_UP_KEY)
CLAUDE = ModelProfile(name="claude", provider="anthropic", model="claude-opus-5-5", max_tokens=16000, effort="high")


def small_agent(reached: list) -> Agent:
    """One data tool and one finishing tool that answer the marker as T-003's tools will (D-5)."""
    async def run_sql(**arguments):
        reached.append(("run_sql", arguments))
        if NOT_AN_OBJECT in arguments:
            raise ToolFailed("Arguments must be a JSON object.")
        return "ok"

    def gate(ctx, output):
        reached.append((ctx.tool_name, output))
        if NOT_AN_OBJECT in output:
            raise ModelRetry("Answer rejected: not an object.")
        return output

    tool = Tool.from_schema(function=run_sql, name="run_sql", description="d", json_schema={"type": "object"},
                            sequential=True)
    agent = Agent(output_type=[ToolOutput(StructuredDict({"type": "object"}), name="submit_answer")], tools=[tool],
                  retries={"tools": 9, "output": 9})
    agent.output_validator(gate)
    return agent


def retrying(turns, tmp_path, limits=Limits(), echo=True, key=MADE_UP_KEY):
    """A RetryingModel around a scripted model, with the pieces a test reads afterwards."""
    inner = scripted_model(turns)
    trace = Trace(tmp_path, "test", echo=echo)
    waited = Waited()
    return RetryingModel(inner, key, limits, trace, waited), inner, trace, waited


def events(trace: Trace, kind: str) -> list:
    # A trace that was never written to has no file yet.
    if not trace.path.exists():
        return []
    return [event for event in map(json.loads, trace.path.read_text().splitlines()) if event["kind"] == kind]


def busy(status=503, **details):
    return raising_turn(ModelHTTPError(status, "some-model", **details))


def test_tc020_the_readme_names_the_install_and_the_eleven_installed_versions():
    lines = (REPO / "README.md").read_text().splitlines()
    assert any("uv pip install" in line and '"pydantic-ai-slim[openai,anthropic]==2.81.0"' in line for line in lines)
    [versions_line] = [line for line in lines if "pydantic-graph==" in line]
    named = dict(re.findall(r"([A-Za-z0-9-]+)==([0-9][0-9A-Za-z.]*)", versions_line))
    assert named == {name: importlib.metadata.version(name) for name in ADDED_PACKAGES}


@pytest.mark.parametrize("tool", ["run_sql", "submit_answer"])
@pytest.mark.parametrize("arguments", ["[]", "[1,2]", '"x"', "1", "7", "null", [1]])
def test_tc031_arguments_that_are_not_an_object_reach_our_code_as_the_marker(tool, arguments, tmp_path):
    reached = []
    model, inner, _, _ = retrying([tool_calls((tool, arguments)), tool_calls(("submit_answer", GOOD))], tmp_path)
    result = small_agent(reached).run_sync("Q", model=model)
    assert NOT_AN_OBJECT == "_arguments_were_not_an_object"
    assert reached == [(tool, {NOT_AN_OBJECT: True}), ("submit_answer", GOOD)]
    assert result.output == GOOD
    assert len(inner.requests) == 2


@pytest.mark.parametrize("tool", ["run_sql", "submit_answer"])
@pytest.mark.parametrize("arguments", [None, ""])
def test_tc031_no_arguments_and_empty_text_arrive_as_an_empty_object_and_are_not_marked(tool, arguments, tmp_path):
    # That such a call then counts as a failed call or a rejected finish is T-003's form check.
    reached = []
    model, _, _, _ = retrying([tool_calls((tool, arguments)), tool_calls(("submit_answer", GOOD))], tmp_path)
    small_agent(reached).run_sync("Q", model=model)
    assert reached[0] == (tool, {})


def test_tc031_objects_and_text_that_is_not_json_pass_through_unchanged(tmp_path):
    reached = []
    turns = [tool_calls(("run_sql", '{"sql": "s"}')), tool_calls(("run_sql", {"sql": "t"})),
             tool_calls(("run_sql", "{bad")), tool_calls(("run_sql", "")), tool_calls(("submit_answer", GOOD))]
    model, inner, _, _ = retrying(turns, tmp_path)
    assert small_agent(reached).run_sync("Q", model=model).output == GOOD
    # The "{bad" call never reaches the tool: the framework sends it back itself (D-11).
    assert reached == [("run_sql", {"sql": "s"}), ("run_sql", {"sql": "t"}), ("run_sql", {}), ("submit_answer", GOOD)]
    assert len(inner.requests) == 5


def test_tc034_two_503s_then_a_reply_wait_15_and_30_and_are_traced(tmp_path, no_real_waiting):
    limits = Limits(max_model_retries=3, model_retry_waits=[15, 30, 60])
    model, inner, trace, waited = retrying([busy(), busy(), tool_calls(("submit_answer", GOOD))], tmp_path, limits)
    assert small_agent([]).run_sync("Q", model=model).output == GOOD
    assert no_real_waiting == [15, 30]
    assert (waited.retries, waited.seconds) == (2, 45)
    retries = events(trace, "model_retry")
    assert [(event["attempt"], event["status"], event["wait_seconds"]) for event in retries] == [(1, 503, 15), (2, 503, 30)]
    assert len(inner.requests) == 3


def test_tc034_each_retry_prints_the_first_versions_line(tmp_path, capsys):
    model, _, _, _ = retrying([busy(429), tool_calls(("submit_answer", GOOD))], tmp_path, echo=False)
    small_agent([]).run_sync("Q", model=model)
    assert capsys.readouterr().out == "model_retry  429: waiting 15s (retry 1 of 3)\n"


def test_tc035_a_503_every_time_is_asked_four_times_and_then_the_error_leaves(tmp_path, no_real_waiting):
    refusals = [busy() for _ in range(6)]
    model, inner, _, waited = retrying(refusals, tmp_path, Limits(max_model_retries=3))
    with pytest.raises(ModelHTTPError) as caught:
        small_agent([]).run_sync("Q", model=model)
    assert caught.value is refusals[3]
    assert len(inner.requests) == 4
    assert waited.retries == 3
    assert no_real_waiting == [15, 30, 60]


@pytest.mark.parametrize("status, limits", [(400, Limits()), (401, Limits()), (503, Limits(max_model_retries=0))])
def test_tc035_a_lasting_refusal_or_retrying_turned_off_asks_once_and_does_not_wait(
        status, limits, tmp_path, no_real_waiting):
    model, inner, trace, waited = retrying([busy(status), busy(status)], tmp_path, limits)
    with pytest.raises(ModelHTTPError):
        small_agent([]).run_sync("Q", model=model)
    assert len(inner.requests) == 1
    assert no_real_waiting == []
    assert waited.retries == 0
    assert events(trace, "model_retry") == []


@pytest.mark.parametrize("retry_after, waited_for", [(500, 120), (5, 15)])
def test_tc035_the_providers_retry_after_is_capped_and_never_shortens_the_schedule(
        retry_after, waited_for, tmp_path, no_real_waiting):
    turns = [busy(429, retry_after=retry_after), tool_calls(("submit_answer", GOOD))]
    model, _, _, _ = retrying(turns, tmp_path)
    small_agent([]).run_sync("Q", model=model)
    assert no_real_waiting == [waited_for]


def test_tc035_more_retries_than_schedule_entries_repeat_the_last_entry(tmp_path, no_real_waiting):
    limits = Limits(max_model_retries=3, model_retry_waits=[1, 2])
    model, _, _, _ = retrying([busy(), busy(), busy(), tool_calls(("submit_answer", GOOD))], tmp_path, limits)
    small_agent([]).run_sync("Q", model=model)
    assert no_real_waiting == [1, 2, 2]


@pytest.mark.parametrize("echo", [True, False])
def test_tc036_a_refusal_that_echoes_the_key_is_only_ever_written_cleaned(echo, tmp_path, capsys):
    # A text body, so the real escape byte is in the framework's message and not a dict's spelling of it.
    body = f"bad key {MADE_UP_KEY} \x1b[2J"
    turns = [busy(503, body=body, hint=f"key {MADE_UP_KEY}"), tool_calls(("submit_answer", GOOD))]
    model, _, trace, _ = retrying(turns, tmp_path, echo=echo)
    small_agent([]).run_sync("Q", model=model)
    printed = capsys.readouterr().out
    written = trace.path.read_text()
    for seen in (printed, written, repr(model)):
        assert MADE_UP_KEY not in seen
        assert "\x1b" not in seen and "\\u001b" not in seen and "\\x1b" not in seen
    [retry] = events(trace, "model_retry")
    assert retry["reason"].count("[key removed]") == 2
    assert len(retry["reason"]) <= 300
    assert "model_retry" in printed


def test_tc037_an_openai_compatible_profile_opens_a_retrying_openai_chat_model(tmp_path, monkeypatch):
    given = []
    monkeypatch.setattr("pydantic_ai.models.wrapper.infer_model", lambda model: given.append(model) or model)
    limits, trace, waited = Limits(), Trace(tmp_path, "q", echo=False), Waited()
    model = open_model(LOCAL, limits, trace, waited)
    assert type(model) is RetryingModel
    assert isinstance(model.wrapped, OpenAIChatModel)
    assert model.wrapped.model_name == "qwen2.5:14b"
    assert model.wrapped.settings == {"max_tokens": 4096}
    assert (model.limits, model.trace, model.waited) == (limits, trace, waited)
    # No model name string reaches the framework, which would pick a provider and a key by itself (D-14).
    assert [isinstance(model, Model) for model in given] == [True]


def test_tc037_an_anthropic_profile_opens_a_retrying_anthropic_model(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    model = open_model(CLAUDE, Limits(), Trace(tmp_path, "q", echo=False), Waited())
    assert type(model) is RetryingModel
    assert isinstance(model.wrapped, AnthropicModel)
    assert model.wrapped.model_name == "claude-opus-5-5"
    settings = model.wrapped.settings
    assert settings["max_tokens"] == 16000
    assert settings["anthropic_effort"] == "high"
    assert settings["anthropic_cache_instructions"] is True
    assert settings["anthropic_cache_tool_definitions"] is True

    no_effort = ModelProfile(name="plain", provider="anthropic", model="claude-sonnet-5-5")
    plain = open_model(no_effort, Limits(), Trace(tmp_path, "q2", echo=False), Waited())
    assert "anthropic_effort" not in plain.wrapped.settings


@pytest.fixture
def sdk_requests(monkeypatch):
    """Fails any SDK request and records it: building a model must not make one (TC-SEC-04)."""
    made = []

    async def spy(*args, **kwargs):
        made.append(kwargs)
        raise AssertionError("an SDK request method was reached")

    monkeypatch.setattr(openai.resources.chat.completions.AsyncCompletions, "create", spy)
    monkeypatch.setattr(anthropic.resources.messages.AsyncMessages, "create", spy)
    return made


@pytest.mark.parametrize("name", ["claude", "sonnet", "local", "gemini"])
def test_tc_sec_04_every_profile_in_harness_toml_opens_with_sdk_retries_off(name, tmp_path, monkeypatch, sdk_requests):
    monkeypatch.setenv("GEMINI_API_KEY", "made-up-gemini-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    profile = load_config(REPO / "harness.toml", name).model
    model = open_model(profile, Limits(), Trace(tmp_path, "q", echo=False), Waited())
    client = model.wrapped.client
    assert client.max_retries == 0
    if profile.provider == "openai_compatible":
        assert isinstance(client, openai.AsyncOpenAI)
        assert client.api_key == profile.api_key
        assert str(client.base_url).rstrip("/") == profile.base_url.rstrip("/")
    else:
        assert isinstance(client, anthropic.AsyncAnthropic)
    assert sdk_requests == []


def test_tc_sec_04_the_whole_file_has_exactly_the_four_profiles_tested_above():
    import tomllib
    assert sorted(tomllib.loads((REPO / "harness.toml").read_text())["models"]) == ["claude", "gemini", "local", "sonnet"]


def test_tc_sec_04_an_openai_compatible_profile_with_no_key_is_refused_before_any_client_is_built(
        tmp_path, monkeypatch, sdk_requests):
    built = []
    monkeypatch.setattr("pydantic_agent.models.AsyncOpenAI", lambda **settings: built.append(settings))
    no_key = ModelProfile(name="keyless", provider="openai_compatible", model="m", base_url="http://localhost:9/v1")
    with pytest.raises(ConfigError, match="Profile 'keyless'"):
        open_model(no_key, Limits(), Trace(tmp_path, "q", echo=False), Waited())
    assert built == []
    assert sdk_requests == []


def test_tc_sec_04_the_sdk_clients_are_built_with_the_profiles_own_settings(tmp_path, monkeypatch):
    built = []

    def recording(real):
        def build(**settings):
            built.append(settings)
            return real(**settings)
        return build

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("pydantic_agent.models.AsyncOpenAI", recording(openai.AsyncOpenAI))
    monkeypatch.setattr("pydantic_agent.models.AsyncAnthropic", recording(anthropic.AsyncAnthropic))
    no_address = ModelProfile(name="hosted", provider="openai_compatible", model="m", api_key=MADE_UP_KEY)
    for profile in (LOCAL, no_address, CLAUDE):
        open_model(profile, Limits(), Trace(tmp_path, profile.name, echo=False), Waited())
    assert built == [{"base_url": "http://localhost:11434/v1", "api_key": MADE_UP_KEY, "max_retries": 0},
                     {"base_url": None, "api_key": MADE_UP_KEY, "max_retries": 0},
                     {"max_retries": 0}]


def test_tc_sec_06_the_banner_and_the_version_check_are_off_and_a_run_writes_no_cache(tmp_path, monkeypatch):
    import os

    from pydantic_ai import _version_check

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    assert pydantic_agent.__name__ == "pydantic_agent"
    assert "PYDANTIC_AI_NO_VERSION_CHECK" in os.environ
    assert _version_check.version_check_enabled() is False
    assert pydantic_ai.BANNER_ENABLED is False
    model, _, _, _ = retrying([tool_calls(("submit_answer", GOOD))], tmp_path / "runs")
    assert small_agent([]).run_sync("Q", model=model).output == GOOD
    assert list(tmp_path.rglob("pydantic-ai")) == []


def test_tc_sec_06_the_package_sets_both_switches_before_it_imports_anything_else():
    import ast

    body = ast.parse((REPO / "pydantic_agent" / "__init__.py").read_text()).body
    imports = [node for node in body if isinstance(node, (ast.Import, ast.ImportFrom))]
    names = sorted(alias.name for node in imports if isinstance(node, ast.Import) for alias in node.names)
    assert names == ["os", "pydantic_ai"]
    assert [node for node in imports if isinstance(node, ast.ImportFrom)] == []
