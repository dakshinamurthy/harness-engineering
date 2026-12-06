from pathlib import Path

import pytest

from harness.config import load_config
from harness.evals import expected_value, is_match, load_questions
from harness.models.openai_compatible_model import _function_spec, _parse_call, calls_from_text
from harness.tools import TOOL_SPECS

ROOT = Path(__file__).resolve().parent.parent


def test_profiles_and_model_override():
    config = load_config(ROOT / "harness.toml", "local", "llama3.1:8b")
    assert config.model.provider == "openai_compatible"
    assert config.model.model == "llama3.1:8b"
    assert load_config(ROOT / "harness.toml").model.name == "claude"


def test_unknown_profile_is_an_error():
    with pytest.raises(ValueError, match="No model profile 'gpt'"):
        load_config(ROOT / "harness.toml", "gpt")


def test_golden_expected_values_compute(warehouse_path):
    config = load_config(ROOT / "harness.toml")
    config = type(config)(config.root, warehouse_path, config.limits, config.model)
    values = {q["id"]: expected_value(config, q) for q in load_questions(ROOT / "evals/golden.toml")}
    assert values["emea-change"] < -20  # the planted March drop
    assert values["emea-driver"] < 0


def test_abs_compare_accepts_either_sign():
    question = {"tolerance": 0.01, "compare": "abs"}
    assert is_match(-1000.0, 1004.0, question)
    assert not is_match(-1000.0, 1004.0, {"tolerance": 0.01})


def test_openai_tool_specs_and_bad_json():
    assert _function_spec(TOOL_SPECS[0])["function"]["name"] == "list_tables"

    class Function:
        name, arguments = "run_sql", "{sql: oops"

    class Call:
        id, function = "c1", Function

    assert "not valid JSON" in _parse_call(Call).parse_error


def test_tool_calls_written_as_text_are_recovered():
    text = 'Here is the call: {"name": "run_sql", "parameters": {"sql": "SELECT 1", "purpose": "x"}}'
    calls = calls_from_text(text)
    assert [(c.name, c.input["sql"]) for c in calls] == [("run_sql", "SELECT 1")]
    assert calls_from_text('{"name":"run_sql","parameters{"broken": 1}}') == []
