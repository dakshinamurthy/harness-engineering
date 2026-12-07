"""Claude through the Anthropic SDK (Messages API, manual tool loop).

The loop is ours rather than the SDK's tool runner because the harness owns
every step: budgets, the submit gate and the trace sit between model turns.
"""

import anthropic

from harness.config import ModelProfile
from harness.models import ModelTurn, ModelUnavailable, ToolCall, retry_after_seconds, safe_error_text

STOPS = {"tool_use": "tool_use", "end_turn": "end", "max_tokens": "max_tokens", "refusal": "refusal"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicSession:
    def __init__(self, profile: ModelProfile, system: str, tools: list, question: str):
        # Credentials: ANTHROPIC_API_KEY or an `ant auth login` profile.
        # max_retries=0: the harness does the retrying, so waits are not doubled and each retry is traced (D7).
        self.client = anthropic.Anthropic(max_retries=0)
        self.profile = profile
        self.system = system
        # strict: the API guarantees tool inputs match the schema.
        self.tools = [{**spec, "strict": True} for spec in tools]
        self.messages = [{"role": "user", "content": question}]

    def _create(self):
        params = {
            "model": self.profile.model, "max_tokens": self.profile.max_tokens,
            "system": self.system, "tools": self.tools, "messages": self.messages,
            # Tools and system prompt repeat every turn; caching makes later turns cheap.
            "cache_control": {"type": "ephemeral"},
        }
        if self.profile.effort:
            params["output_config"] = {"effort": self.profile.effort}
        if self.profile.fallbacks:
            return self.client.beta.messages.create(
                betas=[FALLBACK_BETA], fallbacks=self.profile.fallbacks, **params)
        return self.client.messages.create(**params)

    def step(self) -> ModelTurn:
        try:
            response = self._create()
        except anthropic.APIConnectionError as error:
            # No key to remove: the SDK holds its own credentials, so only the cut applies (D4).
            raise ModelUnavailable(f"Can't reach the Anthropic API: {safe_error_text(str(error), '')}") from error
        except anthropic.AuthenticationError as error:
            # No status: a missing credential is not a temporary refusal, so it is never retried (R-003).
            raise ModelUnavailable("No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.") from error
        except anthropic.APIStatusError as error:
            detail = safe_error_text(error.message, "")
            raise ModelUnavailable(
                f"Anthropic API error {error.status_code}: {detail}", status=error.status_code,
                retry_after=retry_after_seconds(error.response.headers)) from error
        # Append the full content, thinking blocks included, so they go back unchanged.
        self.messages.append({"role": "assistant", "content": response.content})
        text = "".join(block.text for block in response.content if block.type == "text")
        calls = [ToolCall(block.id, block.name, block.input)
                 for block in response.content if block.type == "tool_use"]
        usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens,
                 "cache_read_tokens": response.usage.cache_read_input_tokens or 0}
        return ModelTurn(text, calls, STOPS.get(response.stop_reason, response.stop_reason), usage)

    def add_tool_results(self, results: list) -> None:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": result.call_id, "content": result.content,
             "is_error": result.is_error}
            for result in results]})

    def add_user_note(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})
