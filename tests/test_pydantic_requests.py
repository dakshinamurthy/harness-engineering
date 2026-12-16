"""What the second version really sends to a provider, captured offline (pydantic-agent T-005, design Q-1).

TC-083, TC-084. The real `open_model` runs; the SDK clients it builds carry a mock HTTP transport that records
each request and answers from a list, so no connection is opened (plan P-9). Model requests are allowed only
inside `captured_run`. Every assertion here pins something observed on 2026-12-16 with pydantic-ai-slim 2.81.0;
the README's section on the second version states the same facts.
"""

import json

import httpx2
import pydantic_ai.models
import pytest
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from harness.config import load_config
from harness.loop import NUDGE, system_prompt
from harness.metrics import load_metrics
from harness.tools import TOOL_SPECS
from pydantic_agent import app
from tests.pydantic_support import configure
from tests.test_agent_as_of import MAY_14, project

KEY = "sk-test-MADEUP"
QUESTION = "EMEA March?"
REAL_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPENAI_API_KEY",
                  "OPENAI_BASE_URL")
OPENAI = ('provider = "openai_compatible"\nmodel = "m"\napi_key = "sk-test-MADEUP"\n'
          'base_url = "http://localhost:11434/v1"\n')
ANTHROPIC = 'provider = "anthropic"\nmodel = "claude-m"\nfallbacks = "default"\neffort = "high"\n'
KINDS = ["openai_compatible", "anthropic"]
TOOL_NAMES = [spec["name"] for spec in TOOL_SPECS]
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
UNBACKED = {"answer": "It is 5.", "headline_value": 5, "evidence_query_ids": ["q9"], "caveats": []}
TOOL_FAILURE = "Send exactly one statement; got 2."
REJECTION = "Answer rejected: Cite query ids from successful run_sql calls; unknown or missing: ['q9']."
FRAMEWORK_NUDGE = "Please include your response in a tool call."
# A failed tool, a rejected finish, a reply of text alone, then an accepted finish.
SCRIPT = [("run_sql", {"sql": "SELECT 1; SELECT 2", "purpose": "two"}), ("submit_answer", UNBACKED), "I think so.",
          ("cannot_answer", DECLINE)]
DECLINED = "The model declined the request."
KEPT_STOPPING = "The model kept stopping without submitting an answer."


def openai_reply(turn, finish=""):
    """One chat completion: `turn` is text, or (tool name, arguments)."""
    if isinstance(turn, str):
        message, default = {"role": "assistant", "content": turn}, "stop"
    else:
        call = {"id": "call_1", "type": "function", "function": {"name": turn[0], "arguments": json.dumps(turn[1])}}
        message, default = {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"
    return {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
            "choices": [{"index": 0, "message": message, "finish_reason": finish or default}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def anthropic_reply(turn, stop=""):
    """One Messages API reply: `turn` is text ("" for no content at all), or (tool name, arguments)."""
    if isinstance(turn, str):
        content, default = [{"type": "text", "text": turn}] if turn else [], "end_turn"
    else:
        content, default = [{"type": "tool_use", "id": "toolu_1", "name": turn[0], "input": turn[1]}], "tool_use"
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-m", "content": content,
            "stop_reason": stop or default, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}


REPLY = {OPENAI: openai_reply, ANTHROPIC: anthropic_reply}


def captured_run(monkeypatch, folder, curated_lake, profile, replies):
    """Run `ask` through the real `open_model` against a mock transport. Returns (result, requests, trace events).

    `replies` are sent back in order; an Exception among them is raised by the transport in place of a reply.
    """
    for name in REAL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    remaining, sent = list(replies), []

    def answer(request):
        sent.append(request)
        reply = remaining.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return httpx2.Response(200, json=reply)

    def client():
        return httpx2.AsyncClient(transport=httpx2.MockTransport(answer))

    monkeypatch.setattr("pydantic_agent.models.AsyncOpenAI",
                        lambda **options: AsyncOpenAI(http_client=client(), **options))
    # The first version's Anthropic profiles hold no key; the made-up one stands in for the environment's.
    monkeypatch.setattr("pydantic_agent.models.AsyncAnthropic",
                        lambda **options: AsyncAnthropic(api_key=KEY, http_client=client(), **options))
    folder.mkdir(exist_ok=True)
    config = load_config(configure(project(folder, curated_lake), profile, max_submit_attempts=3))
    with pydantic_ai.models.override_allow_model_requests(True):
        result, trace = app.ask(config, QUESTION, echo=False, as_of=MAY_14)
    return result, sent, [json.loads(line) for line in trace.read_text().splitlines()]


def bodies(sent):
    return [json.loads(request.content) for request in sent]


def scripted_bodies(monkeypatch, tmp_path, curated_lake, profile):
    result, sent, events = captured_run(monkeypatch, tmp_path, curated_lake, profile,
                                        [REPLY[profile](turn) for turn in SCRIPT])
    assert (result.status, result.tool_errors, result.rejected_answers, len(sent)) == ("cannot_answer", 1, 1, 4)
    return bodies(sent), sent, events


def prompt_of(tmp_path):
    return system_prompt(load_metrics(tmp_path / "metrics.toml"), MAY_14)


# TC-083, Q-1 (e) (f), R-004: an OpenAI-compatible server gets the harness's prompt, the question and six tools.
def test_tc083_an_openai_compatible_request_holds_the_prompt_the_question_and_the_six_tools(monkeypatch, tmp_path,
                                                                                         curated_lake):
    (first, *_), sent, _ = scripted_bodies(monkeypatch, tmp_path, curated_lake, OPENAI)
    assert first["messages"] == [{"role": "system", "content": prompt_of(tmp_path)},
                                 {"role": "user", "content": QUESTION}]
    assert [tool["function"]["name"] for tool in first["tools"]] == TOOL_NAMES
    assert [tool["function"]["description"] for tool in first["tools"]] == [spec["description"] for spec in TOOL_SPECS]
    assert {tool["type"] for tool in first["tools"]} == {"function"}
    # Nothing else rides along: no native tool, no response format, no extra switch.
    assert set(first) == {"model", "messages", "tools", "tool_choice", "stream", "max_completion_tokens"}
    assert (first["model"], first["stream"], first["max_completion_tokens"]) == ("m", False, 16000)
    assert {(request.url.host, request.url.path) for request in sent} == {("localhost", "/v1/chat/completions")}
    assert {request.headers["authorization"] for request in sent} == {f"Bearer {KEY}"}


# TC-083, Q-1 (e) (f), R-004: the same for the Anthropic API, where the prompt and the last tool are marked to cache.
def test_tc083_an_anthropic_request_holds_the_prompt_the_question_and_the_six_tools(monkeypatch, tmp_path,
                                                                                 curated_lake):
    (first, *_), sent, _ = scripted_bodies(monkeypatch, tmp_path, curated_lake, ANTHROPIC)
    cached = {"type": "ephemeral", "ttl": "5m"}
    assert first["system"] == [{"type": "text", "text": prompt_of(tmp_path), "cache_control": cached}]
    assert first["messages"] == [{"role": "user", "content": [{"type": "text", "text": QUESTION}]}]
    assert [tool["name"] for tool in first["tools"]] == TOOL_NAMES
    assert [tool["description"] for tool in first["tools"]] == [spec["description"] for spec in TOOL_SPECS]
    assert [tool["input_schema"] for tool in first["tools"]] == [spec["input_schema"] for spec in TOOL_SPECS]
    # A native tool would carry a "type"; ours hold only these keys (security F-8).
    assert [set(tool) - {"cache_control"} for tool in first["tools"]] == [{"name", "description", "input_schema"}] * 6
    assert [tool.get("cache_control") for tool in first["tools"]] == [None] * 5 + [cached]
    assert set(first) == {"model", "system", "messages", "tools", "tool_choice", "stream", "max_tokens",
                          "output_config"}
    assert (first["model"], first["max_tokens"], first["output_config"]) == ("claude-m", 16000, {"effort": "high"})
    assert {(request.url.host, request.url.path) for request in sent} == {("api.anthropic.com", "/v1/messages")}
    assert all(KEY in request.headers["authorization"] for request in sent)


# Found by the capture, beyond Q-1's list: the framework forces a tool call on every request.
@pytest.mark.parametrize("profile, forced", [(OPENAI, "required"), (ANTHROPIC, {"type": "any"})], ids=KINDS)
def test_tc083_every_request_tells_the_model_it_must_call_a_tool(profile, forced, monkeypatch, tmp_path,
                                                                 curated_lake):
    requests, _, _ = scripted_bodies(monkeypatch, tmp_path, curated_lake, profile)
    assert [body["tool_choice"] for body in requests] == [forced] * 4


# TC-084, Q-1 (a): no error flag exists on this API, so the framework wraps the text in {"error": ...}.
def test_tc084_an_openai_compatible_server_gets_errors_wrapped_and_the_nudge_as_a_system_message(
        monkeypatch, tmp_path, curated_lake):
    _, failed_tool, rejected, nudged = (body["messages"][-1] for body in
                                        scripted_bodies(monkeypatch, tmp_path, curated_lake, OPENAI)[0])
    assert failed_tool == {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"error": TOOL_FAILURE},
                                                                                        separators=(",", ":"))}
    assert rejected == {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"error": REJECTION},
                                                                                     separators=(",", ":"))}
    assert nudged == {"role": "system", "content": FRAMEWORK_NUDGE} and FRAMEWORK_NUDGE != NUDGE


# TC-084, Q-1 (a): the Anthropic API has the flag, so the harness's text goes unchanged with is_error set.
def test_tc084_the_anthropic_api_gets_errors_flagged_and_the_nudge_in_system_tags_in_a_user_turn(
        monkeypatch, tmp_path, curated_lake):
    _, failed_tool, rejected, nudged = (body["messages"][-1] for body in
                                        scripted_bodies(monkeypatch, tmp_path, curated_lake, ANTHROPIC)[0])
    for message, text in ((failed_tool, TOOL_FAILURE), (rejected, REJECTION)):
        assert message == {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1",
                                                        "content": [{"type": "text", "text": text}],
                                                        "is_error": True}]}
    assert nudged == {"role": "user", "content": [{"type": "text", "text": f"<system>{FRAMEWORK_NUDGE}</system>"}]}


# TC-084, Q-1 (b): the first version sends strict on every tool to Claude and on none to an OpenAI-compatible server.
def test_tc084_strict_schemas_are_not_sent_to_anthropic_and_are_sent_for_four_tools_to_openai(monkeypatch, tmp_path,
                                                                                           curated_lake):
    (tmp_path / "a").mkdir()
    (anthropic, *_), _, _ = scripted_bodies(monkeypatch, tmp_path / "a", curated_lake, ANTHROPIC)
    assert not any("strict" in tool for tool in anthropic["tools"])
    (openai, *_), _, _ = scripted_bodies(monkeypatch, tmp_path / "b", curated_lake, OPENAI)
    strict = [tool["function"]["name"] for tool in openai["tools"] if tool["function"].get("strict")]
    # The framework marks the schemas it judges strict-compatible; query_metric and cannot_answer are not.
    assert strict == ["list_tables", "describe_table", "run_sql", "submit_answer"]


# TC-084, Q-1 (c): the profile's fallbacks never reach the request; the trace says the setting was ignored.
def test_tc084_the_fallbacks_setting_is_not_sent_and_is_named_in_the_trace(monkeypatch, tmp_path, curated_lake):
    requests, sent, events = scripted_bodies(monkeypatch, tmp_path, curated_lake, ANTHROPIC)
    assert not any("fallbacks" in body or "betas" in body for body in requests)
    assert not any("anthropic-beta" in request.headers for request in sent)
    assert [event["settings"] for event in events if event["kind"] == "setting_ignored"] == [["fallbacks"]]


# TC-084, Q-1 (d): a refusal with no content ends the run with the first version's words.
@pytest.mark.parametrize("profile, reply", [
    (OPENAI, openai_reply("", finish="content_filter")),
    (ANTHROPIC, anthropic_reply("", stop="refusal")),
], ids=KINDS)
def test_tc084_a_refusal_with_no_content_ends_the_run_as_declined(profile, reply, monkeypatch, tmp_path,
                                                                 curated_lake):
    result, sent, _ = captured_run(monkeypatch, tmp_path, curated_lake, profile, [reply])
    assert (result.status, result.reason, len(sent)) == ("failed", DECLINED, 1)


# TC-084, Q-1 (d): a refusal that comes with text is treated as a reply of text alone and nudged. The first
# version ends at once on the stop reason. Listed in the README as a difference.
@pytest.mark.parametrize("profile, reply", [
    (OPENAI, openai_reply("I can't help with that.", finish="content_filter")),
    (ANTHROPIC, anthropic_reply("I can't help with that.", stop="refusal")),
], ids=KINDS)
def test_tc084_a_refusal_with_text_is_nudged_twice_then_fails_as_a_model_that_kept_stopping(
        profile, reply, monkeypatch, tmp_path, curated_lake):
    result, sent, _ = captured_run(monkeypatch, tmp_path, curated_lake, profile, [reply] * 3)
    assert (result.status, result.reason, len(sent)) == ("failed", KEPT_STOPPING, 3)


# R-012 through the real client: a refused connection is a failed run with the first version's words, not a crash.
@pytest.mark.parametrize("profile, reason", [
    (OPENAI, "Can't reach http://localhost:11434/v1. Is the local server running?"),
    (ANTHROPIC, "Can't reach the Anthropic API: Connection to api.anthropic.com failed: Connection refused"),
], ids=KINDS)
def test_a_refused_connection_is_a_failed_run_in_the_first_versions_words(profile, reason, monkeypatch, tmp_path,
                                                                         curated_lake):
    result, sent, _ = captured_run(monkeypatch, tmp_path, curated_lake, profile,
                                   [httpx2.ConnectError("Connection refused")])
    assert (result.status, result.reason, len(sent)) == ("failed", reason, 1)


def test_model_requests_are_refused_again_once_a_captured_run_is_over(monkeypatch, tmp_path, curated_lake):
    captured_run(monkeypatch, tmp_path, curated_lake, OPENAI, [openai_reply(("cannot_answer", DECLINE))])
    assert pydantic_ai.models.ALLOW_MODEL_REQUESTS is False
