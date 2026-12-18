"""Loads harness.toml: limits, warehouse path and the model profile to use."""

import math
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


MAX_RETRY_WAIT_SECONDS = 3600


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
    max_model_retries: int = 3
    # A list, not a tuple: a scorecard's limits are compared with what JSON reads back (D6).
    model_retry_waits: list = field(default_factory=lambda: [15, 30, 60])


@dataclass(frozen=True)
class ModelProfile:
    name: str
    provider: str  # "anthropic" or "openai_compatible"
    model: str
    max_tokens: int = 16000
    effort: str = ""
    fallbacks: str = ""
    base_url: str = ""
    # Left out of repr so a printed or logged profile or Config cannot show the key (SC-001, review F2).
    api_key: str = field(default="", repr=False)
    api_key_env: str = ""  # name of the environment variable holding the key; the key itself is never in the file
    recover_text_tool_calls: bool = False


@dataclass(frozen=True)
class Config:
    root: Path
    warehouse_path: Path
    limits: Limits
    model: ModelProfile
    # Default None keeps four-field Configs working; ask then uses root / data/lake, as load_config does (D-5).
    lake_root: Path | None = None


@dataclass(frozen=True)
class Settings:
    """What a command needs when it uses no model: no profile is resolved and no key is read (dashboard-tile D-2)."""
    root: Path
    lake_root: Path
    limits: Limits


PROVIDERS = {"anthropic", "openai_compatible"}


def load_config(path: Path, model_name: str = "", model_id: str = "") -> Config:
    """Read the config file and resolve one model profile.

    model_name picks a [models.<name>] profile; model_id overrides its model string,
    handy for trying another local model without editing the file.
    """
    raw = _read(path)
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
    # The same three values load_settings gives, from the one place that works them out (dashboard-tile PA-3).
    lake, limits = _tables(path, raw)
    settings = _settings(path, lake, _limits(limits))
    return Config(
        root=settings.root,
        warehouse_path=settings.root / raw.get("warehouse", {}).get("path", "data/warehouse.duckdb"),
        limits=settings.limits,
        model=profile,
        lake_root=settings.lake_root,
    )


def load_settings(path: Path) -> Settings:
    """The project root, the lake root and the limits, or a one-line ConfigError naming the file.

    It looks at no model profile and reads no key, so a command that calls no model runs with
    a profile whose key variable is unset (dashboard-tile D-2).
    """
    lake, limits = _tables(path, _read(path))
    try:
        return _settings(path, lake, _limits(limits))
    except ConfigError as error:
        raise ConfigError(f"{path.name}: {error}") from None


def _read(path: Path) -> dict:
    """The file as TOML; a missing, unreadable or malformed file is one line, not a traceback (PA-3)."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path.name} at {path} cannot be read: {error}".replace("\n", " ")) from None


def _settings(path: Path, lake: dict, limits: Limits) -> Settings:
    root = path.parent.resolve()
    return Settings(root=root, lake_root=root / lake.get("root", "data/lake"), limits=limits)


def _tables(path: Path, raw: dict) -> tuple[dict, dict]:
    """The [lake] and [limits] tables as written, each empty when the file has none."""
    return _table(path, raw, "lake"), _table(path, raw, "limits")


def _table(path: Path, raw: dict, name: str) -> dict:
    table = raw.get(name, {})
    if not isinstance(table, dict):
        # The file's name is part of the message, so every command says which file (dashboard-tile review CR-14).
        raise ConfigError(f"{path.name}: {name} must be a table, written as [{name}].")
    return table


def _limits(settings: dict) -> Limits:
    """The [limits] table as Limits, or a ConfigError naming what is wrong with it."""
    known = list(Limits.__dataclass_fields__)
    unknown = [name for name in settings if name not in known]
    if unknown:
        # A misspelt setting would otherwise be a TypeError traceback (review finding 4).
        raise ConfigError(f"[limits] has unknown settings: {', '.join(unknown)}. "
                          f"Known settings: {', '.join(known)}.")
    limits = Limits(**settings)
    _check_retry_settings(limits)
    return limits


def _check_retry_settings(limits: Limits) -> None:
    """Refuse retry settings the retry rule could not count or wait with (D6)."""
    count = limits.max_model_retries
    # bool is a kind of int in Python, so `true` would otherwise load as one retry.
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ConfigError("[limits] max_model_retries must be a whole number of 0 or more; 0 turns retrying off.")
    waits = limits.model_retry_waits
    if not isinstance(waits, list) or not waits or not all(_is_a_wait(wait) for wait in waits):
        raise ConfigError("[limits] model_retry_waits must be a list of one or more positive numbers of seconds, "
                          f"each at most {MAX_RETRY_WAIT_SECONDS}, such as [15, 30, 60].")


def _is_a_wait(value) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # TOML allows inf, nan and numbers too large to sleep for; none of those waits could end (review finding 2).
    return math.isfinite(value) and 0 < value <= MAX_RETRY_WAIT_SECONDS


def _with_api_key(profile: ModelProfile) -> ModelProfile:
    """The profile with its key resolved, or a ConfigError when its key settings are wrong (D1)."""
    _check_key_settings(profile)
    if not profile.api_key_env:
        return profile
    # The key is kept only in memory.
    return ModelProfile(**{**profile.__dict__, "api_key": _key_from_environment(profile)})


def _check_key_settings(profile: ModelProfile) -> None:
    """Refuse key settings in harness.toml that are malformed or that this provider cannot use."""
    name = profile.name
    _check_setting_is_text(profile, "api_key", "put it in quotes.")
    _check_setting_is_text(profile, "api_key_env", "put the variable's name in quotes.")
    if profile.provider == "anthropic":
        _check_anthropic_sets_no_key(profile)
        return
    if profile.api_key and profile.api_key_env:
        raise ConfigError(f"Profile '{name}' sets both api_key and api_key_env; keep one.")
    # Without a key of its own, the OpenAI client would send OPENAI_API_KEY to this profile's base_url (Q-B).
    if not profile.api_key and not profile.api_key_env:
        raise ConfigError(f"Profile '{name}' (openai_compatible) has no api_key or api_key_env; "
                          "set one so no other provider's key is sent to its base_url.")
    # A blank value would pass the rule above and then fail later with a misleading message (review F5).
    if profile.api_key_env and not profile.api_key_env.strip():
        raise ConfigError(f"Profile '{name}' has a blank api_key_env; "
                          "name the environment variable that holds the key.")
    if profile.api_key and not profile.api_key.strip():
        raise ConfigError(f"Profile '{name}' has a blank api_key; give it a value or use api_key_env.")


def _check_setting_is_text(profile: ModelProfile, setting: str, how_to_fix: str) -> None:
    # TOML allows numbers and lists here; os.environ and the HTTP client would fail on them with a traceback.
    if not isinstance(getattr(profile, setting), str):
        raise ConfigError(f"Profile '{profile.name}' has an {setting} that is not text; {how_to_fix}")


def _check_anthropic_sets_no_key(profile: ModelProfile) -> None:
    # The Anthropic client never reads these settings, so a run would quietly use another account (review F3).
    if profile.api_key or profile.api_key_env:
        raise ConfigError(f"Profile '{profile.name}' (anthropic) sets api_key or api_key_env, which would be ignored: "
                          "Claude profiles use the Anthropic sign-in (`ant auth login`) or ANTHROPIC_API_KEY. "
                          "Remove the setting.")


def _key_from_environment(profile: ModelProfile) -> str:
    """The key held by the profile's variable; the messages name the variable, never any part of its value."""
    variable = profile.api_key_env
    source = f"Profile '{profile.name}' reads its API key from {variable}, which"
    key = os.environ.get(variable, "")
    if not key.strip():
        raise ConfigError(f"{source} is not set. Export it in your shell; do not put the key in harness.toml.")
    # An HTTP header cannot carry these, and the client's own error would hold the key
    # or blame the network (review F1).
    if key != key.strip():
        raise ConfigError(f"{source} has spaces or line breaks around it. Export it again without them.")
    if not key.isascii():
        raise ConfigError(f"{source} has a character that is not plain ASCII. Copy the key again and export it.")
    return key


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
