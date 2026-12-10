"""Model failures say what they are, and the retry settings load (model-retry T-001)."""

import anthropic
import httpx2
import openai
import pytest

from harness.__main__ import main
from harness.config import ConfigError, Limits, ModelProfile, load_config
from harness.evals import run_evals
from harness.models import ModelUnavailable, retry_after_seconds
from harness.models.anthropic_model import AnthropicSession
from harness.models.openai_compatible_model import OpenAICompatibleSession
from tests.test_api_key_env import FAKE_KEY, SHIPPED, write_config
from tests.test_eval_scorecard import GOLDEN, curated_files, make_config, only_scorecard, right_answer, script

CLAUDE = '[models.claude]\nprovider = "anthropic"\nmodel = "c"\n'
LOCAL = ModelProfile("local", "openai_compatible", "m", base_url="http://user:pw@localhost:1/v1", api_key=FAKE_KEY)
OPENAI_REQUEST = httpx2.Request("POST", "http://localhost:1/v1/chat/completions")
ANTHROPIC_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
COUNT_MESSAGE = "[limits] max_model_retries must be a whole number of 0 or more; 0 turns retrying off."
WAITS_MESSAGE = ("[limits] model_retry_waits must be a list of one or more positive numbers of seconds, each at most 3600, "
                 "such as [15, 30, 60].")


def refused(sdk_request, status, headers=None):
    return httpx2.Response(status, headers=headers, request=sdk_request)


def openai_failure(monkeypatch, error):
    """The ModelUnavailable the real OpenAI-compatible adapter raises when its client raises `error`."""
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", fail)
    session = OpenAICompatibleSession(LOCAL, "system", [], "question")
    with pytest.raises(ModelUnavailable) as unavailable:
        session.step()
    return unavailable.value


def anthropic_failure(monkeypatch, error):
    """The ModelUnavailable the real Anthropic adapter raises when its client raises `error`."""
    def fail(*args, **kwargs):
        raise error

    # The SDK only needs some credential to build a client; nothing is sent.
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr("anthropic.resources.messages.Messages.create", fail)
    session = AnthropicSession(ModelProfile("claude", "anthropic", "claude-test"), "system", [], "question")
    with pytest.raises(ModelUnavailable) as unavailable:
        session.step()
    return unavailable.value


def test_model_unavailable_keeps_its_text_and_defaults_to_no_status():
    plain = ModelUnavailable("server down")
    assert (str(plain), plain.args, plain.status, plain.retry_after) == ("server down", ("server down",), None, None)
    busy = ModelUnavailable("busy", status=429, retry_after=2.0)
    assert (str(busy), busy.status, busy.retry_after) == ("busy", 429, 2.0)


# TC-001
def test_a_429_from_the_openai_compatible_adapter_carries_its_status(monkeypatch):
    error = openai.APIStatusError("slow down", response=refused(OPENAI_REQUEST, 429), body=None)
    unavailable = openai_failure(monkeypatch, error)
    assert str(unavailable) == "Model server error 429: slow down"
    assert (unavailable.status, unavailable.retry_after) == (429, None)


# TC-001
def test_a_429_from_the_anthropic_adapter_carries_its_status(monkeypatch):
    error = anthropic.APIStatusError("slow down", response=refused(ANTHROPIC_REQUEST, 429), body=None)
    unavailable = anthropic_failure(monkeypatch, error)
    assert str(unavailable) == "Anthropic API error 429: slow down"
    assert (unavailable.status, unavailable.retry_after) == (429, None)


# TC-002
@pytest.mark.parametrize("headers, seconds", [
    ({"retry-after": "40"}, 40.0),
    ({"Retry-After": "40"}, 40.0),
    ({"retry-after": "1.5"}, 1.5),
    ({"retry-after": "0"}, 0.0),
    ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
    ({"retry-after": "soon"}, None),
    ({"retry-after": ""}, None),
    ({"retry-after": "-5"}, None),
    ({"retry-after": "nan"}, None),
    ({"retry-after": "inf"}, None),
    ({}, None),
])
def test_retry_after_is_seconds_only_when_the_header_is_a_plain_number(headers, seconds):
    assert retry_after_seconds(httpx2.Headers(headers)) == seconds


# TC-002
@pytest.mark.parametrize("value, seconds", [("40", 40.0), ("Wed, 21 Oct 2026 07:28:00 GMT", None), ("-5", None)])
def test_each_adapter_reads_retry_after_from_the_response(monkeypatch, value, seconds):
    headers = {"retry-after": value}
    from_openai = openai.APIStatusError("busy", response=refused(OPENAI_REQUEST, 503, headers), body=None)
    from_anthropic = anthropic.APIStatusError("busy", response=refused(ANTHROPIC_REQUEST, 529, headers), body=None)
    assert openai_failure(monkeypatch, from_openai).retry_after == seconds
    assert openai_failure(monkeypatch, from_openai).status == 503
    assert anthropic_failure(monkeypatch, from_anthropic).retry_after == seconds
    assert anthropic_failure(monkeypatch, from_anthropic).status == 529


# TC-003
def test_connection_failures_have_no_status_and_todays_messages(monkeypatch):
    local = openai_failure(monkeypatch, openai.APIConnectionError(message="refused", request=OPENAI_REQUEST))
    assert str(local) == "Can't reach http://localhost:1/v1. Is the local server running?"
    assert (local.status, local.retry_after) == (None, None)
    claude = anthropic_failure(monkeypatch, anthropic.APIConnectionError(message="refused", request=ANTHROPIC_REQUEST))
    assert str(claude) == "Can't reach the Anthropic API: refused"
    assert (claude.status, claude.retry_after) == (None, None)


# TC-003
def test_a_missing_anthropic_credential_has_no_status_and_todays_message(monkeypatch):
    response = refused(ANTHROPIC_REQUEST, 401, {"retry-after": "40"})
    denied = anthropic.AuthenticationError("denied", response=response, body=None)
    unavailable = anthropic_failure(monkeypatch, denied)
    assert str(unavailable) == "No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY."
    assert (unavailable.status, unavailable.retry_after) == (None, None)


# TC-004
def test_each_adapter_builds_its_client_without_the_sdks_own_retries(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    claude = AnthropicSession(ModelProfile("claude", "anthropic", "claude-test"), "system", [], "question")
    local = OpenAICompatibleSession(LOCAL, "system", [], "question")
    assert claude.client.max_retries == 0
    assert local.client.max_retries == 0


# TC-005
def test_retry_settings_default_to_three_retries_and_the_shipped_waits():
    assert (Limits().max_model_retries, Limits().model_retry_waits) == (3, [15, 30, 60])
    assert Limits().model_retry_waits is not Limits().model_retry_waits
    shipped = load_config(SHIPPED).limits
    assert (shipped.max_model_retries, shipped.model_retry_waits) == (3, [15, 30, 60])
    assert "max_model_retries = 3" in SHIPPED.read_text() and "model_retry_waits = [15, 30, 60]" in SHIPPED.read_text()


# TC-005
def test_retry_settings_in_the_config_file_are_loaded(tmp_path):
    config_file = write_config(tmp_path, f"[limits]\nmax_model_retries = 0\nmodel_retry_waits = [2, 4.5]\n{CLAUDE}")
    limits = load_config(config_file).limits
    assert (limits.max_model_retries, limits.model_retry_waits) == (0, [2, 4.5])
    assert limits.max_steps == Limits().max_steps
    without = load_config(write_config(tmp_path, CLAUDE)).limits
    assert (without.max_model_retries, without.model_retry_waits) == (3, [15, 30, 60])


# TC-006
@pytest.mark.parametrize("setting, message", [
    ("max_model_retries = -1", COUNT_MESSAGE),
    ("max_model_retries = 1.5", COUNT_MESSAGE),
    ("max_model_retries = 3.0", COUNT_MESSAGE),
    ("max_model_retries = true", COUNT_MESSAGE),
    ('max_model_retries = "3"', COUNT_MESSAGE),
    ("model_retry_waits = []", WAITS_MESSAGE),
    ("model_retry_waits = [15, 0]", WAITS_MESSAGE),
    ("model_retry_waits = [-1]", WAITS_MESSAGE),
    ("model_retry_waits = [15, true]", WAITS_MESSAGE),
    ('model_retry_waits = ["15"]', WAITS_MESSAGE),
    ('model_retry_waits = "15"', WAITS_MESSAGE),
    ("model_retry_waits = 15", WAITS_MESSAGE),
    ("model_retry_waits = [inf]", WAITS_MESSAGE),
    ("model_retry_waits = [nan]", WAITS_MESSAGE),
])
def test_a_bad_retry_setting_stops_the_command_with_one_line(monkeypatch, tmp_path, capsys, setting, message):
    config_file = write_config(tmp_path, f"[limits]\n{setting}\n{CLAUDE}")
    with pytest.raises(ConfigError) as bad:
        load_config(config_file)
    assert str(bad.value) == message
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "eval", "--questions", str(GOLDEN)])
    opened = script(monkeypatch, [])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"harness: error: {message}\n"
    assert opened == []
    assert sorted(item.name for item in tmp_path.iterdir()) == ["harness.toml"]


# TC-007
def test_a_scorecard_records_both_retry_settings(monkeypatch, tmp_path, warehouse_path, con, limits):
    assert (limits.max_model_retries, limits.model_retry_waits) == (3, [15, 30, 60])
    config = make_config(tmp_path, warehouse_path, limits)
    script(monkeypatch, right_answer("emea-march"))
    run_evals(config, GOLDEN, "emea-march")
    recorded = only_scorecard(config)["setup"]["limits"]
    assert (recorded["max_model_retries"], recorded["model_retry_waits"]) == (3, [15, 30, 60])
    assert recorded == limits.__dict__
