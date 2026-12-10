"""Fixes from the model-retry review (.sdlc/model-retry/review.md, findings 1, 2, 4, 5 and note 6)."""

import traceback
from types import SimpleNamespace

import anthropic
import openai
import pytest

from harness.__main__ import main
from harness.config import ConfigError, ModelProfile, load_config
from harness.loop import run_agent
from harness.models import ModelUnavailable
from harness.models.anthropic_model import AnthropicSession
from harness.models.openai_compatible_model import OpenAICompatibleSession
from tests.conftest import warehouse_toolbox
from harness.trace import Trace
from tests.test_api_key_env import FAKE_KEY, write_config
from tests.test_loop import ScriptedSession
from tests.test_model_errors import ANTHROPIC_REQUEST, CLAUDE, LOCAL, OPENAI_REQUEST, WAITS_MESSAGE, refused
from tests.test_model_retry import busy


# Finding 1: an interrupt during the wait must not print the provider's raw error, which may echo the key
def test_an_interrupt_during_the_wait_carries_no_provider_error(con, limits, tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise openai.APIStatusError(f"quota for {FAKE_KEY} used up", response=refused(OPENAI_REQUEST, 429), body=None)

    def interrupted(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", refuse)
    monkeypatch.setattr("harness.model_retry.wait", interrupted)
    session = OpenAICompatibleSession(LOCAL, "system", [], "question")
    with pytest.raises(KeyboardInterrupt) as stopped:
        run_agent(session, warehouse_toolbox(con, limits), limits, Trace(tmp_path, "test", echo=False))
    assert stopped.value.__context__ is None and stopped.value.__cause__ is None
    assert FAKE_KEY not in "".join(traceback.format_exception(stopped.value))


# Finding 2: a wait the system cannot sleep for is a config error, not a crash at the first retry
@pytest.mark.parametrize("setting", ["model_retry_waits = [1e300]", "model_retry_waits = [15, 3601]"])
def test_a_wait_over_an_hour_is_a_config_error(tmp_path, setting):
    with pytest.raises(ConfigError) as bad:
        load_config(write_config(tmp_path, f"[limits]\n{setting}\n{CLAUDE}"))
    assert str(bad.value) == WAITS_MESSAGE
    assert load_config(write_config(tmp_path, f"[limits]\nmodel_retry_waits = [3600]\n{CLAUDE}"))


# Finding 4: a misspelt [limits] key is one line naming it, not a traceback
def test_an_unknown_limits_setting_is_a_config_error_naming_it(monkeypatch, tmp_path, capsys):
    config_file = write_config(tmp_path, f"[limits]\nmax_retries = 3\nmax_stepz = 4\n{CLAUDE}")
    message = ("[limits] has unknown settings: max_retries, max_stepz. Known settings: max_steps, max_tool_errors, "
               "max_submit_attempts, query_timeout_seconds, max_rows_fetched, preview_rows, max_model_retries, "
               "model_retry_waits.")
    with pytest.raises(ConfigError) as bad:
        load_config(config_file)
    assert str(bad.value) == message
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "ask", "question"])
    assert main() == 2
    assert capsys.readouterr().err == f"harness: error: {message}\n"


def chat_reply():
    message = SimpleNamespace(content="done", tool_calls=None,
                              model_dump=lambda exclude_none: {"role": "assistant", "content": "done"})
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")], usage=None)


# Finding 5: a refused call records nothing, so the retried call sends the same conversation
def test_openai_compatible_session_records_one_reply_after_a_refused_call(monkeypatch):
    replies = [openai.APIStatusError("busy", response=refused(OPENAI_REQUEST, 429), body=None), chat_reply()]
    sent = []

    def create(*args, **kwargs):
        sent.append(list(kwargs["messages"]))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr("openai.resources.chat.completions.Completions.create", create)
    session = OpenAICompatibleSession(LOCAL, "system", [], "question")
    with pytest.raises(ModelUnavailable):
        session.step()
    assert len(session.messages) == 2
    assert session.step().text == "done"
    assert sent[0] == sent[1] and session.messages[2:] == [{"role": "assistant", "content": "done"}]


def test_anthropic_session_records_one_reply_with_its_thinking_after_a_refused_call(monkeypatch):
    blocks = [SimpleNamespace(type="thinking", thinking="hm", signature="s"), SimpleNamespace(type="text", text="done")]
    usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=0)
    replies = [anthropic.APIStatusError("overloaded", response=refused(ANTHROPIC_REQUEST, 529), body=None),
               SimpleNamespace(content=blocks, stop_reason="end_turn", usage=usage)]
    sent = []

    def create(*args, **kwargs):
        sent.append(list(kwargs["messages"]))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr("anthropic.resources.messages.Messages.create", create)
    session = AnthropicSession(ModelProfile("claude", "anthropic", "claude-test"), "system", [], "question")
    with pytest.raises(ModelUnavailable) as busy_server:
        session.step()
    assert busy_server.value.status == 529 and len(session.messages) == 1
    assert session.step().text == "done"
    assert sent[0] == sent[1] and session.messages[1:] == [{"role": "assistant", "content": blocks}]


# Note 6: one retry is "1 retry"
def test_giving_up_after_one_retry_says_1_retry(con, limits, tmp_path):
    from dataclasses import replace
    one = replace(limits, max_model_retries=1)
    session = ScriptedSession([busy(), busy()])
    result = run_agent(session, warehouse_toolbox(con, one), one, Trace(tmp_path, "test", echo=False))
    assert result.reason == "Model server error 429: slow down (after 1 retry)"
