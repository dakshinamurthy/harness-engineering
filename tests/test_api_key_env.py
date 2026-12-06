"""A profile's API key read from the environment: the key rules, the one-line error and what a run records."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from harness.__main__ import main
from harness.config import ConfigError, load_config
from harness.models.openai_compatible_model import OpenAICompatibleSession
from tests.test_eval_scorecard import GOLDEN, PROFILE_FIELDS, right_answer, script

SHIPPED = Path(__file__).resolve().parent.parent / "harness.toml"
FAKE_KEY = "sk-test-SECRET"
GEMINI = {
    "provider": "openai_compatible",
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "model": "gemini-4-hydrogen",
    "api_key_env": "GEMINI_API_KEY",
    "max_tokens": 16000,
    "recover_text_tool_calls": False,
}


def write_config(tmp_path, profiles, warehouse="warehouse.duckdb"):
    """A harness.toml in tmp_path, so anything a command writes lands there."""
    config_file = tmp_path / "harness.toml"
    config_file.write_text(f'default_model = "claude"\n[warehouse]\npath = "{warehouse}"\n{profiles}')
    return config_file


def gemini_command(monkeypatch, tmp_path, warehouse, *command):
    section = SHIPPED.read_text().split("[models.gemini]")[1]
    config_file = write_config(tmp_path, "[models.gemini]" + section, warehouse)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "--model", "gemini", *command])


# TC-001
def test_key_is_read_from_the_environment_and_model_id_still_overrides(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    profile = load_config(SHIPPED, "gemini", "other-id").model
    assert (profile.provider, profile.model) == ("openai_compatible", "other-id")
    assert profile.api_key == FAKE_KEY and profile.api_key_env == "GEMINI_API_KEY"
    session = OpenAICompatibleSession(profile, "system", [], "question")
    assert session.client.api_key == FAKE_KEY


def test_a_key_is_used_as_given_without_trimming(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", f" {FAKE_KEY}\n")
    assert load_config(SHIPPED, "gemini").model.api_key == f" {FAKE_KEY}\n"


# TC-002
@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_blank_variable_is_refused_naming_variable_and_profile(monkeypatch, value):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    if value is not None:
        monkeypatch.setenv("GEMINI_API_KEY", value)
    with pytest.raises(ConfigError) as refused:
        load_config(SHIPPED, "gemini")
    assert isinstance(refused.value, ValueError)
    assert str(refused.value) == ("Profile 'gemini' reads its API key from GEMINI_API_KEY, which is not set. "
                                  "Export it in your shell; do not put the key in harness.toml.")


# TC-003
def test_api_key_and_api_key_env_together_are_refused(monkeypatch, tmp_path):
    monkeypatch.setenv("X_API_KEY", FAKE_KEY)
    config_file = write_config(tmp_path, '[models.x]\nprovider = "openai_compatible"\nmodel = "m"\n'
                                         f'api_key = "{FAKE_KEY}"\napi_key_env = "X_API_KEY"\n')
    with pytest.raises(ConfigError) as refused:
        load_config(config_file, "x")
    assert str(refused.value) == "Profile 'x' sets both api_key and api_key_env; keep one."


# TC-004
def test_openai_compatible_profile_with_no_key_source_is_refused(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    config_file = write_config(tmp_path, '[models.x]\nprovider = "openai_compatible"\nmodel = "m"\n'
                                         '[models.claude]\nprovider = "anthropic"\nmodel = "c"\n')
    with pytest.raises(ConfigError) as refused:
        load_config(config_file, "x")
    assert str(refused.value) == ("Profile 'x' (openai_compatible) has no api_key or api_key_env; "
                                  "set one so no other provider's key is sent to its base_url.")
    assert FAKE_KEY not in str(refused.value)
    assert load_config(config_file, "claude").model.api_key == ""


# TC-005
def test_claude_and_local_load_as_before_without_the_variable(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert load_config(SHIPPED).model.name == "claude"
    assert load_config(SHIPPED, "claude").model.api_key == ""
    local = load_config(SHIPPED, "local").model
    assert (local.api_key, local.api_key_env) == ("ollama", "")


# TC-006
def test_shipped_gemini_profile_names_the_variable_and_holds_no_key():
    text = SHIPPED.read_text()
    shipped = tomllib.loads(text)
    assert shipped["models"]["gemini"] == GEMINI
    assert "api_key =" not in text.split("[models.gemini]")[1]
    assert shipped["default_model"] == "claude"


# TC-007
@pytest.mark.parametrize("command", [["eval", "--questions", str(GOLDEN)], ["ask", "q"], ["init-data"]])
def test_missing_key_stops_the_command_with_one_line_and_no_file(monkeypatch, tmp_path, capsys, command):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    gemini_command(monkeypatch, tmp_path, "warehouse.duckdb", *command)
    opened = script(monkeypatch, [])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.count("\n") == 1
    assert printed.err.startswith("harness: error: Profile 'gemini' reads its API key from GEMINI_API_KEY")
    assert opened == []
    assert sorted(item.name for item in tmp_path.iterdir()) == ["harness.toml"]


# TC-008
def test_unknown_profile_still_raises(monkeypatch, tmp_path):
    config_file = write_config(tmp_path, '[models.claude]\nprovider = "anthropic"\nmodel = "c"\n')
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "--model", "gpt", "init-data"])
    with pytest.raises(ValueError, match="No model profile 'gpt'") as raised:
        main()
    assert not isinstance(raised.value, ConfigError)


# TC-012
def test_passing_gemini_eval_records_no_key(monkeypatch, tmp_path, warehouse_path, con, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    gemini_command(monkeypatch, tmp_path, warehouse_path, "eval", "--only", "emea-march", "--questions", str(GOLDEN))
    opened = script(monkeypatch, right_answer(con, "emea-march"))
    assert main() == 0
    (scorecard,) = (tmp_path / "evals" / "results").iterdir()
    (trace,) = (tmp_path / "runs").iterdir()
    card = json.loads(scorecard.read_text())
    assert len(opened) == 1 and card["status"] == "complete"
    assert card["setup"]["profile"]["name"] == "gemini" and set(card["setup"]["profile"]) == PROFILE_FIELDS
    printed = capsys.readouterr()
    for text in (scorecard.read_text(), trace.read_text(), printed.out, printed.err):
        for secret in (FAKE_KEY, "api_key", "GEMINI_API_KEY"):
            assert secret not in text


# TC-013
def test_readme_shows_how_to_run_gemini_and_holds_no_key():
    readme = (SHIPPED.parent / "README.md").read_text()
    assert "read -s GEMINI_API_KEY && export GEMINI_API_KEY" in readme
    assert "in the shell" in readme
    assert "--model gemini eval --only emea-march" in readme
    assert "--model gemini eval --repeat 3" in readme
    assert "--model-id <name>" in readme
    for key_shape in (r"AIza[0-9A-Za-z_-]{10,}", r"AQ\.[0-9A-Za-z_-]{10,}", r"sk-[A-Za-z0-9]{10,}"):
        assert not re.search(key_shape, readme)
    assert "Scorecards hold\nno API key" in readme
