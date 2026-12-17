"""From a model profile to a PydanticAI model we built ourselves, retried by the harness's rule (D-12, D-14)."""

import json
from dataclasses import replace

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openai import OpenAIProvider

from harness import model_retry
from harness.compare_read import clean
from harness.config import ConfigError, Limits, ModelProfile
from harness.model_retry import RETRY_AFTER_CAP, TEMPORARY_STATUSES, Waited
from harness.models import safe_error_text
from harness.trace import Trace

# What a tool or the gate receives in place of arguments that were valid JSON but not an object. The
# framework would otherwise raise out of the run, or answer the model without our counters seeing it
# (design D-5, amendment A-1).
NOT_AN_OBJECT = "_arguments_were_not_an_object"
REASON_LIMIT = 300


class RetryingModel(WrapperModel):
    """A model whose temporary refusals are waited out and traced, and whose replies are normalised."""

    # limit: five parameters. The retry rule needs each of these for one run, and bundling them into
    # an object made only for this call would be indirection with a single caller (design D-12).
    def __init__(self, wrapped: Model, api_key: str, limits: Limits, trace: Trace, waited: Waited):
        super().__init__(wrapped)
        self.limits = limits
        self.trace = trace
        self.waited = waited
        # Requests the run asked for, retries of one request not counted. The framework's own count leaves
        # out a request that ended in an error, which the first version counts as a step (review finding 4).
        self.asked = 0
        # Kept only to take the key out of error text before it is written (security F-1).
        self._api_key = api_key

    async def request(self, messages, model_settings, model_request_parameters) -> ModelResponse:
        self.asked += 1
        retries = 0
        while True:
            try:
                response = await self.wrapped.request(messages, model_settings, model_request_parameters)
                return _with_object_arguments(response)
            except ModelHTTPError as error:
                # The framework's own error leaves unchanged; run.py words the failure reason (D-16).
                if not self._may_retry(error, retries):
                    raise
                refusal = error
            # The wait is outside the handler, as in harness/model_retry.py: an interrupt raised inside
            # it would print the provider's raw error as its context, and that text may echo the key.
            retries += 1
            self._wait_before_retry(refusal, retries)

    async def close(self) -> None:
        """Close the provider client. Awaited inside the run's event loop: left open, its connections are
        closed later on a loop that no longer exists, which prints "Event loop is closed" between runs."""
        # A scripted model in the tests has no client.
        client = getattr(self.wrapped, "client", None)
        if client is not None:
            await client.close()

    def _may_retry(self, error: ModelHTTPError, retries: int) -> bool:
        return error.status_code in TEMPORARY_STATUSES and retries < self.limits.max_model_retries

    def _wait_before_retry(self, refusal: ModelHTTPError, retry: int) -> None:
        seconds = _wait_seconds(self.limits.model_retry_waits, retry, refusal.retry_after)
        self.waited.retries += 1
        self.waited.seconds += seconds
        # `.message` only, cleaned of the key and of control characters; never str(error) (security F-1).
        reason = clean(safe_error_text(refusal.message, self._api_key), REASON_LIMIT)
        self.trace.notice(
            "model_retry",
            f"{refusal.status_code}: waiting {seconds:g}s (retry {retry} of {self.limits.max_model_retries})",
            attempt=retry, status=refusal.status_code, wait_seconds=seconds, reason=reason)
        # Called through the module so the tests' one replaceable name covers this version too (plan P-4).
        # It blocks the event loop on purpose: a run is one conversation with nothing else to do meanwhile.
        model_retry.wait(seconds)


def open_model(profile: ModelProfile, limits: Limits, trace: Trace, waited: Waited) -> RetryingModel:
    """The profile's model, built on a client of our own so no model name string picks a provider or a key (D-14)."""
    if profile.provider == "anthropic":
        return RetryingModel(_anthropic_model(profile), profile.api_key, limits, trace, waited)
    # Without a key of its own, the OpenAI client would send OPENAI_API_KEY to this profile's base_url (plan P-11).
    if not profile.api_key:
        raise ConfigError(f"Profile '{profile.name}' (openai_compatible) has no API key; "
                          "set api_key or api_key_env so no other provider's key is sent to its base_url.")
    # The SDK's own retries are off: they would not appear in the trace or in the run's retry count (D-12).
    client = AsyncOpenAI(base_url=profile.base_url or None, api_key=profile.api_key, max_retries=0)
    model = OpenAIChatModel(profile.model, provider=OpenAIProvider(openai_client=client),
                            settings={"max_tokens": profile.max_tokens})
    return RetryingModel(model, profile.api_key, limits, trace, waited)


def _anthropic_model(profile: ModelProfile) -> AnthropicModel:
    # No key is passed: ANTHROPIC_API_KEY or `ant auth login` work as in the first version (security F-4).
    client = AsyncAnthropic(max_retries=0)
    settings = {"max_tokens": profile.max_tokens, "anthropic_cache_instructions": True,
                "anthropic_cache_tool_definitions": True}
    if profile.effort:
        settings["anthropic_effort"] = profile.effort
    return AnthropicModel(profile.model, provider=AnthropicProvider(anthropic_client=client), settings=settings)


def _wait_seconds(schedule: list, retry: int, retry_after: float | None) -> float:
    """The same rule as harness/model_retry.py: the last wait repeats, and a capped retry-after can only lengthen it."""
    scheduled = schedule[min(retry, len(schedule)) - 1]
    if retry_after is None:
        return scheduled
    return max(scheduled, min(retry_after, RETRY_AFTER_CAP))


def _with_object_arguments(response: ModelResponse) -> ModelResponse:
    parts = [_with_object_argument(part) if isinstance(part, ToolCallPart) else part for part in response.parts]
    return replace(response, parts=parts)


def _with_object_argument(call: ToolCallPart) -> ToolCallPart:
    if _is_valid_json_but_not_an_object(call.args):
        return replace(call, args={NOT_AN_OBJECT: True})
    return call


def _is_valid_json_but_not_an_object(arguments) -> bool:
    # None and "" are read by the framework as no arguments, and text that is not JSON is sent back
    # to the model by the framework itself (D-11): all three are left alone.
    if arguments is None or isinstance(arguments, dict):
        return False
    if not isinstance(arguments, str):
        return True
    if not arguments:
        return False
    try:
        return not isinstance(json.loads(arguments), dict)
    except json.JSONDecodeError:
        return False
