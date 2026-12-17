"""Every model or framework error ends the second version's run as failed, in the first version's words, with no
key and no control character in what is written (pydantic-agent T-004). Offline.

TC-066 to TC-069, TC-SEC-01a, TC-SEC-05.
"""

import json

import pytest
from pydantic_ai.exceptions import (ContentFilterError, ModelAPIError, ModelAuthenticationError,
                                    UnexpectedModelBehavior)

from tests.pydantic_support import configure, connection_error, http_error, scripted_ask, tool_calls
from tests.test_agent_as_of import project

KEY = "sk-test-SECRET"
ANTHROPIC = 'provider = "anthropic"\nmodel = "m"\n'
WITH_CREDENTIALS_IN_URL = ('provider = "openai_compatible"\nmodel = "m"\napi_key = "sk-test-SECRET"\n'
                           'base_url = "https://u:p@host:1/v1?key=sk-test-SECRET"\n')
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
FINISH = tool_calls(("cannot_answer", DECLINE))
BUSY_DETAIL = "status_code: 503, model_name: m, body: busy"
NO_CREDENTIALS = "No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY."
# What a gateway that echoes the request could send back: the key, a screen-clearing sequence, and length.
HOSTILE_BODY = (f"echo {KEY} \x1b[2J " * 100)[:2000]


def assert_failed(result, events, reason):
    assert (result.status, result.reason, result.answer) == ("failed", reason, {})
    assert [event["kind"] for event in events][-2:] == ["run_failed", "run_end"]
    assert (events[-1]["status"], events[-1]["reason"]) == ("failed", reason)


def test_tc066_two_503s_are_waited_out_and_the_run_answers(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    result, _, _ = scripted_ask(monkeypatch, config_file, [http_error(503), http_error(503), FINISH])
    assert (result.status, result.model_retries, result.retry_wait_seconds) == ("cannot_answer", 2, 45)


@pytest.mark.parametrize("profile, prefix", [("", "Model server error"), (ANTHROPIC, "Anthropic API error")])
def test_tc066_a_503_every_time_fails_in_the_providers_words_after_the_retries(profile, prefix, monkeypatch,
                                                                              tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), profile)
    result, events, model = scripted_ask(monkeypatch, config_file, [http_error(503)] * 5)
    assert_failed(result, events, f"{prefix} 503: {BUSY_DETAIL} (after 3 retries)")
    assert len(model.requests) == 4 and result.model_retries == 3


def test_tc066_one_retry_is_worded_in_the_singular(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_model_retries=1)
    result, events, _ = scripted_ask(monkeypatch, config_file, [http_error(503)] * 3)
    assert_failed(result, events, f"Model server error 503: {BUSY_DETAIL} (after 1 retry)")


def test_tc066_with_retrying_turned_off_a_503_names_no_retries(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), max_model_retries=0)
    result, events, model = scripted_ask(monkeypatch, config_file, [http_error(503)] * 2)
    assert_failed(result, events, f"Model server error 503: {BUSY_DETAIL}")
    assert len(model.requests) == 1


def test_tc066_a_400_is_not_retried_and_names_no_retries(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    result, events, model = scripted_ask(monkeypatch, config_file, [http_error(400, "bad request"), FINISH])
    assert_failed(result, events, "Model server error 400: status_code: 400, model_name: m, body: bad request")
    assert len(model.requests) == 1 and result.model_retries == 0


def test_tc067_an_unreachable_server_is_named_without_the_credentials_in_its_address(monkeypatch, tmp_path,
                                                                                     curated_lake):
    config_file = configure(project(tmp_path, curated_lake), WITH_CREDENTIALS_IN_URL)
    result, events, _ = scripted_ask(monkeypatch, config_file, [connection_error(f"refused {KEY}")])
    assert_failed(result, events, "Can't reach https://host:1/v1. Is the local server running?")


def test_tc067_an_unreachable_anthropic_api_is_named_with_the_cleaned_detail(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), ANTHROPIC)
    result, events, _ = scripted_ask(monkeypatch, config_file, [connection_error("Connection\x1b[2J error.")])
    assert_failed(result, events, "Can't reach the Anthropic API: Connection?[2J error.")


def test_tc067_an_anthropic_authentication_error_says_how_to_sign_in(monkeypatch, tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), ANTHROPIC)
    refused = http_error(401, {"error": "invalid x-api-key"}, ModelAuthenticationError)
    result, events, model = scripted_ask(monkeypatch, config_file, [refused, FINISH])
    assert_failed(result, events, NO_CREDENTIALS)
    assert len(model.requests) == 1


@pytest.mark.parametrize("profile, error, reason", [
    ("", http_error(401, "no", ModelAuthenticationError),
     "Model server error 401: status_code: 401, model_name: m, body: no"),
    (ANTHROPIC, http_error(400, "no"), "Anthropic API error 400: status_code: 400, model_name: m, body: no"),
    ("", connection_error(), "Can't reach . Is the local server running?"),
    (ANTHROPIC, connection_error(), "Can't reach the Anthropic API: Connection error."),
    (ANTHROPIC, http_error(401, "no", ModelAuthenticationError), NO_CREDENTIALS),
    ("", ContentFilterError("filtered", body="B"), "The model declined the request."),
    ("", UnexpectedModelBehavior("bad", body="B"), "PydanticAI stopped the run: bad"),
    (ANTHROPIC, UnexpectedModelBehavior("bad"), "PydanticAI stopped the run: bad"),
    # A model error that is neither a status nor a connection error, such as a request deadline (D-16, last row).
    ("", ModelAPIError("m", "slow provider", body="B"), "PydanticAI stopped the run: slow provider"),
])
def test_tc068_every_framework_error_is_a_failed_run_with_the_tables_text(profile, error, reason, monkeypatch,
                                                                         tmp_path, curated_lake):
    config_file = configure(project(tmp_path, curated_lake), profile)
    result, events, _ = scripted_ask(monkeypatch, config_file, [tool_calls(("list_tables", {})), error])
    assert_failed(result, events, reason)
    # Two steps: the request that failed counts, as in the first version (review finding 4; the user's
    # decision of 2026-12-17 changed this from 1).
    assert (result.steps, result.tool_calls) == (2, 1)


def test_tc068_a_plain_bug_is_raised_not_turned_into_a_failed_run(monkeypatch, tmp_path, curated_lake):
    config_file = project(tmp_path, curated_lake)
    with pytest.raises(RuntimeError, match="a bug of ours"):
        scripted_ask(monkeypatch, config_file, [RuntimeError("a bug of ours")])


@pytest.mark.parametrize("turns, kept", [
    ([http_error(400, f"echo {KEY}")], True),
    ([connection_error(f"refused {KEY}")], False),
    ([http_error(503, f"echo {KEY}")] * 4, True),
])
def test_tc069_the_key_reaches_no_reason_no_trace_line_and_no_terminal(turns, kept, monkeypatch, tmp_path,
                                                                       curated_lake, capsys):
    config_file = configure(project(tmp_path, curated_lake), WITH_CREDENTIALS_IN_URL)
    result, _, _ = scripted_ask(monkeypatch, config_file, turns, echo=True)
    [trace_file] = (tmp_path / "runs").iterdir()
    written = result.reason + trace_file.read_text() + capsys.readouterr().out
    assert result.status == "failed" and KEY not in written
    assert ("[key removed]" in result.reason) == kept


@pytest.mark.parametrize("error, prefix, suffix", [
    (UnexpectedModelBehavior("bad " + HOSTILE_BODY, body=HOSTILE_BODY), "PydanticAI stopped the run: ", ""),
    (http_error(500, HOSTILE_BODY), "Model server error 500: ", " (after 3 retries)"),
    (http_error(400, HOSTILE_BODY), "Model server error 400: ", ""),
])
def test_tc_sec_01a_a_hostile_error_body_is_cut_and_stripped_of_the_key_and_of_escapes(
        error, prefix, suffix, monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    result, _, _ = scripted_ask(monkeypatch, config_file, [error] * 4, echo=True)
    [trace_file] = (tmp_path / "runs").iterdir()
    written = result.reason + trace_file.read_text() + capsys.readouterr().out
    assert KEY not in written and "\x1b" not in written and "\\u001b" not in written
    assert result.reason.startswith(prefix) and result.reason.endswith(suffix)
    detail = result.reason[len(prefix):len(result.reason) - len(suffix)]
    assert 0 < len(detail) <= 300 and "[key removed]" in detail


def test_tc_sec_05_a_tool_name_with_an_escape_sequence_is_printed_cleaned_and_traced_whole(monkeypatch, tmp_path,
                                                                                         curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    name = "x\x1b[2J"
    result, events, _ = scripted_ask(monkeypatch, config_file, [tool_calls((name, {})), FINISH], echo=True)
    assert "\x1b" not in capsys.readouterr().out
    [turn] = [event for event in events if event["kind"] == "model_turn" and event["tool_calls"][0]["name"] == name]
    assert turn["tool_calls"] == [{"name": name, "input": {}}]
    assert (result.status, result.tool_errors) == ("cannot_answer", 1)
