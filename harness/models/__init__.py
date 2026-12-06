"""Model adapters. The loop talks to a ModelSession; each provider implements one.

A session keeps the conversation in its provider's own format. That matters for
Claude: its thinking blocks must be sent back exactly as received, which a
lowest-common-denominator message format would lose.
"""

from dataclasses import dataclass, field
from typing import Protocol

from harness.config import ModelProfile


class ModelUnavailable(Exception):
    """The model server could not be reached or rejected the request."""


KEY_REMOVED = "[key removed]"
ERROR_TEXT_LIMIT = 300


def safe_error_text(text: str, key: str) -> str:
    """Server or SDK error text, made safe to store as a failure reason.

    The text ends up in scorecards, traces and the console, and a server may
    echo the API key it was sent, so the key is taken out (R-004). The cut
    comes after the replace: cutting first could leave part of a key that lay
    across the limit, which the replace would then no longer match.
    """
    if key:
        text = text.replace(key, KEY_REMOVED)
    return text[:ERROR_TEXT_LIMIT]


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict
    parse_error: str = ""  # set when the model sent arguments that are not valid JSON


@dataclass
class ModelTurn:
    text: str
    tool_calls: list
    stop: str  # "tool_use", "end", "max_tokens" or "refusal"
    usage: dict = field(default_factory=dict)
    recovered_from_text: bool = False  # tool calls were parsed out of plain text


@dataclass
class ToolResultMessage:
    call_id: str
    content: str
    is_error: bool = False


class ModelSession(Protocol):
    def step(self) -> ModelTurn: ...
    def add_tool_results(self, results: list) -> None: ...
    def add_user_note(self, text: str) -> None: ...


def open_session(profile: ModelProfile, system: str, tools: list, question: str) -> ModelSession:
    # Imported here so a local-only setup never needs the other provider's SDK configured.
    if profile.provider == "anthropic":
        from harness.models.anthropic_model import AnthropicSession
        return AnthropicSession(profile, system, tools, question)
    from harness.models.openai_compatible_model import OpenAICompatibleSession
    return OpenAICompatibleSession(profile, system, tools, question)
