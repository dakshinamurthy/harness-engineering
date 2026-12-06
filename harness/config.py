"""Loads harness.toml: limits, warehouse path and the model profile to use."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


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
    return Config(
        root=root,
        warehouse_path=root / raw.get("warehouse", {}).get("path", "data/warehouse.duckdb"),
        limits=Limits(**raw.get("limits", {})),
        model=profile,
    )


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
