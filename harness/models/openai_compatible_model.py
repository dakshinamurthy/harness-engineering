"""Any OpenAI-compatible chat server: Ollama, LM Studio, llama.cpp server, vLLM.

Local models are where the harness earns its keep: they send malformed tool
arguments, stop without answering and invent columns more often. This adapter
reports those problems to the loop instead of hiding them.
"""

import json
import re

import openai

from harness.config import ModelProfile, without_credentials
from harness.models import ModelTurn, ModelUnavailable, ToolCall, retry_after_seconds, safe_error_text

STOPS = {"tool_calls": "tool_use", "stop": "end", "length": "max_tokens", "content_filter": "refusal"}


def _function_spec(spec: dict) -> dict:
    return {"type": "function", "function": {
        "name": spec["name"], "description": spec["description"], "parameters": spec["input_schema"]}}


def _parse_call(call) -> ToolCall:
    raw = call.function.arguments or "{}"
    try:
        arguments = json.loads(raw)
    except json.JSONDecodeError as error:
        return ToolCall(call.id, call.function.name, {}, parse_error=f"Arguments are not valid JSON ({error}): {raw[:200]}")
    if not isinstance(arguments, dict):
        return ToolCall(call.id, call.function.name, {}, parse_error=f"Arguments must be a JSON object: {raw[:200]}")
    return ToolCall(call.id, call.function.name, arguments)


def calls_from_text(text: str) -> list:
    """Find tool calls a model wrote as JSON text, e.g. {"name": "run_sql", "parameters": {...}}.

    Small local models often do this instead of using the tool-calling channel.
    Only well-formed JSON is recovered; anything else stays a plain-text turn.
    """
    decoder = json.JSONDecoder()
    calls = []
    for match in re.finditer(r'\{\s*"name"', text):
        try:
            payload, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        arguments = payload.get("parameters", payload.get("arguments"))
        if isinstance(payload.get("name"), str) and isinstance(arguments, dict):
            calls.append(ToolCall(f"text-call-{len(calls) + 1}", payload["name"], arguments))
    return calls


def _as_native_message(calls: list) -> dict:
    """Rewrite a recovered turn as a real tool-call message so the history stays valid."""
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": call.id, "type": "function",
         "function": {"name": call.name, "arguments": json.dumps(call.input)}}
        for call in calls]}


class OpenAICompatibleSession:
    def __init__(self, profile: ModelProfile, system: str, tools: list, question: str):
        # max_retries=0: the harness does the retrying, so waits are not doubled and each retry is traced (D7).
        self.client = openai.OpenAI(
            base_url=profile.base_url or None, api_key=profile.api_key or None, max_retries=0)
        self.profile = profile
        self.tools = [_function_spec(spec) for spec in tools]
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]

    def step(self) -> ModelTurn:
        try:
            response = self.client.chat.completions.create(
                model=self.profile.model, messages=self.messages, tools=self.tools,
                max_tokens=self.profile.max_tokens)
        except openai.APIConnectionError as error:
            # The message becomes a scorecard's failure_reason and a trace line,
            # so the URL goes in without its credentials (R-008).
            address = without_credentials(self.profile.base_url)
            raise ModelUnavailable(f"Can't reach {address}. Is the local server running?") from error
        except openai.APIStatusError as error:
            detail = safe_error_text(error.message, self.profile.api_key)
            raise ModelUnavailable(
                f"Model server error {error.status_code}: {detail}", status=error.status_code,
                retry_after=retry_after_seconds(error.response.headers)) from error
        choice = response.choices[0]
        text = choice.message.content or ""
        calls = [_parse_call(call) for call in choice.message.tool_calls or []]
        recovered = not calls and self.profile.recover_text_tool_calls and calls_from_text(text)
        if recovered:
            calls = recovered
            self.messages.append(_as_native_message(calls))
        else:
            self.messages.append(choice.message.model_dump(exclude_none=True))
        usage = {}
        if response.usage:
            usage = {"input_tokens": response.usage.prompt_tokens, "output_tokens": response.usage.completion_tokens}
        stop = "tool_use" if calls else STOPS.get(choice.finish_reason, choice.finish_reason or "end")
        return ModelTurn(text, calls, stop, usage, recovered_from_text=bool(recovered))

    def add_tool_results(self, results: list) -> None:
        for result in results:
            content = f"ERROR: {result.content}" if result.is_error else result.content
            self.messages.append({"role": "tool", "tool_call_id": result.call_id, "content": content})

    def add_user_note(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})
