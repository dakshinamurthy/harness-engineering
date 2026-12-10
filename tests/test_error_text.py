"""Server and SDK error text is cleaned before it becomes a failure reason (R-004, D4)."""

import json

import anthropic
import httpx2
import openai
import pytest

from harness.__main__ import main
from harness.config import ModelProfile
from harness.models import ModelUnavailable, safe_error_text
from harness.models.anthropic_model import AnthropicSession
from tests.test_api_key_env import FAKE_KEY, gemini_command
from tests.test_eval_scorecard import GOLDEN, curated_files

MARKER = "[key removed]"
OPENAI_PREFIX = "Model server error 400: "
# The key sits at the start and again across character 300, where a cut-first order would leave a fragment.
LONG_WITH_KEY = (f"bad key {FAKE_KEY} " + "x" * 280 + FAKE_KEY + "y" * 2000)[:2000]


def response(sdk_request, status):
    # httpx2 is the HTTP library both SDKs are built on; a status error needs one of its responses.
    return httpx2.Response(status, request=sdk_request)


# TC-009
@pytest.mark.parametrize("text, key, expected", [
    (f"a {FAKE_KEY} b {FAKE_KEY}", FAKE_KEY, f"a {MARKER} b {MARKER}"),
    ("short text", "", "short text"),
    ("short text", FAKE_KEY, "short text"),
    ("z" * 2000, FAKE_KEY, "z" * 300),
    (f"{FAKE_KEY} " + "z" * 2000, "", (f"{FAKE_KEY} " + "z" * 2000)[:300]),
])
def test_safe_error_text_replaces_the_key_then_cuts(text, key, expected):
    assert safe_error_text(text, key) == expected


# TC-009
def test_a_key_lying_across_character_300_leaves_no_fragment():
    cleaned = safe_error_text("x" * 295 + FAKE_KEY + "y" * 100, FAKE_KEY)
    assert cleaned == ("x" * 295 + MARKER)[:300]
    assert len(cleaned) == 300 and "sk-" not in cleaned


# TC-010
def test_server_error_holding_the_key_leaves_no_key_anywhere(monkeypatch, tmp_path, warehouse_path, capsys):
    def reject(*args, **kwargs):
        sent = httpx2.Request("POST", "https://host.test/v1/chat/completions")
        raise openai.APIStatusError(LONG_WITH_KEY, response=response(sent, 400), body=None)

    assert len(LONG_WITH_KEY) == 2000 and LONG_WITH_KEY.count(FAKE_KEY) == 2
    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", reject)
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    gemini_command(monkeypatch, tmp_path, warehouse_path, "eval", "--only", "emea-march", "--questions", str(GOLDEN))
    main()
    (scorecard,) = (tmp_path / "evals" / "results").iterdir()
    (trace,) = (tmp_path / "runs").iterdir()
    card = json.loads(scorecard.read_text())
    reason = card["runs"][0]["failure_reason"]
    assert card["status"] == "complete"
    # The second key lay across character 300: its marker is cut short, and no part of the key is left.
    assert reason == OPENAI_PREFIX + (f"bad key {MARKER} " + "x" * 280 + MARKER)[:300]
    assert len(reason) == len(OPENAI_PREFIX) + 300 and "sk-" not in reason
    assert reason in json.dumps(card["summary"]["failure_reasons"])
    # The trace carries the reason on its run_end line; run_failed only marks the event.
    assert '"run_failed"' in trace.read_text()
    ended = json.loads(trace.read_text().splitlines()[-1])
    assert (ended["kind"], ended["reason"]) == ("run_end", reason)
    printed = capsys.readouterr()
    for text in (scorecard.read_text(), trace.read_text(), printed.out, printed.err):
        assert FAKE_KEY not in text and "sk-test" not in text


def anthropic_failure(monkeypatch, error):
    """The ModelUnavailable message the real Anthropic adapter gives when its client raises `error`."""
    def fail(*args, **kwargs):
        raise error

    # The SDK only needs some credential to build a client; nothing is sent.
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr("anthropic.resources.messages.Messages.create", fail)
    session = AnthropicSession(ModelProfile("claude", "anthropic", "claude-test"), "system", [], "question")
    with pytest.raises(ModelUnavailable) as unavailable:
        session.step()
    return str(unavailable.value)


# TC-011
@pytest.mark.parametrize("text, kept", [("e" * 2000, "e" * 300), ("overloaded", "overloaded")])
def test_anthropic_error_text_is_cut_to_300_characters(monkeypatch, text, kept):
    sent = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    status = anthropic.APIStatusError(text, response=response(sent, 500), body=None)
    assert anthropic_failure(monkeypatch, status) == f"Anthropic API error 500: {kept}"
    connection = anthropic.APIConnectionError(message=text, request=sent)
    assert anthropic_failure(monkeypatch, connection) == f"Can't reach the Anthropic API: {kept}"


# TC-011: the fixed credentials message never passes through the cut
def test_anthropic_missing_credentials_message_is_unchanged(monkeypatch):
    sent = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    denied = anthropic.AuthenticationError("d" * 2000, response=response(sent, 401), body=None)
    assert anthropic_failure(monkeypatch, denied) == (
        "No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.")
