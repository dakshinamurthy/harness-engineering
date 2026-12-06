"""Loads harness.toml: limits, warehouse path and the model profile to use."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


class ConfigError(ValueError):
    """A profile's key settings are wrong; main() prints this as one line instead of a traceback (D3)."""


@dataclass(frozen=True)
class Limits:
    max_steps: int = 20
    max_tool_errors: int = 6
    max_submit_attempts: int = 3
    query_timeout_seconds: float = 10
    max_rows_fetched: int = 10000
    preview_rows: int = 20


@dataclass(frozen=True)
class ModelProfile:
    name: str
    provider: str  # "anthropic" or "openai_compatible"
    model: str
    max_tokens: int = 16000
    effort: str = ""
    fallbacks: str = ""
    base_url: str = ""
    api_key: str = ""
    api_key_env: str = ""  # name of the environment variable holding the key; the key itself is never in the file
    recover_text_tool_calls: bool = False


@dataclass(frozen=True)
class Config:
    root: Path
    warehouse_path: Path
    limits: Limits
    model: ModelProfile


PROVIDERS = {"anthropic", "openai_compatible"}


def load_config(path: Path, model_name: str = "", model_id: str = "") -> Config:
    """Read the config file and resolve one model profile.

    model_name picks a [models.<name>] profile; model_id overrides its model string,
    handy for trying another local model without editing the file.
    """
    raw = tomllib.loads(path.read_text())
    root = path.parent.resolve()
    profiles = raw.get("models", {})
    name = model_name or raw.get("default_model", "")
    if name not in profiles:
        raise ValueError(f"No model profile '{name}' in {path}. Profiles: {', '.join(profiles) or 'none'}")
    profile = ModelProfile(name=name, **profiles[name])
    if profile.provider not in PROVIDERS:
        raise ValueError(f"Profile '{name}' has provider '{profile.provider}'; use one of {sorted(PROVIDERS)}")
    if model_id:
        profile = ModelProfile(**{**profile.__dict__, "model": model_id})
    profile = _with_api_key(profile)
    return Config(
        root=root,
        warehouse_path=root / raw.get("warehouse", {}).get("path", "data/warehouse.duckdb"),
        limits=Limits(**raw.get("limits", {})),
        model=profile,
    )


def _with_api_key(profile: ModelProfile) -> ModelProfile:
    """The profile with its key resolved, or a ConfigError when its key settings are wrong (D1)."""
    name, variable = profile.name, profile.api_key_env
    if profile.api_key and variable:
        raise ConfigError(f"Profile '{name}' sets both api_key and api_key_env; keep one.")
    if not variable:
        # Without a key of its own, the OpenAI client would send OPENAI_API_KEY to this profile's base_url (Q-B).
        if profile.provider == "openai_compatible" and not profile.api_key:
            raise ConfigError(f"Profile '{name}' (openai_compatible) has no api_key or api_key_env; "
                              "set one so no other provider's key is sent to its base_url.")
        return profile
    key = os.environ.get(variable, "")
    if not key.strip():
        raise ConfigError(f"Profile '{name}' reads its API key from {variable}, which is not set. "
                          "Export it in your shell; do not put the key in harness.toml.")
    # The key is kept only in memory, as given: trimming could change a value the server would accept.
    return ModelProfile(**{**profile.__dict__, "api_key": key})


def public_profile(profile: ModelProfile) -> dict:
    """The profile as it may be written to a trace or a scorecard."""
    # Fields are named one by one so a secret added to ModelProfile later is not recorded by default (SC-001).
    return {
        "name": profile.name,
        "provider": profile.provider,
        "model": profile.model,
        "effort": profile.effort,
        "max_tokens": profile.max_tokens,
        "fallbacks": profile.fallbacks,
        "recover_text_tool_calls": profile.recover_text_tool_calls,
        "base_url": without_credentials(profile.base_url),
    }


def without_credentials(url: str) -> str:
    """The URL as it may be written to a trace, a scorecard or an error message."""
    # Gateways take keys as user:password@ or in the query string, so neither is recorded (D3).
    parts = urlsplit(url)
    host = parts.netloc.rpartition("@")[2]
    return urlunsplit(parts._replace(netloc=host, query=""))
