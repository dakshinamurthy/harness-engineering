from dataclasses import replace
from pathlib import Path

import pytest

from harness.config import load_config
from harness.evals import expected_value, is_match, load_questions
from harness.models.openai_compatible_model import _function_spec, _parse_call, calls_from_text
from harness.tools import TOOL_SPECS
from tests.golden_metric_data import CASES, GOLDEN, QUESTION_BY_CASE

ROOT = Path(__file__).resolve().parent.parent


def test_profiles_and_model_override():
    config = load_config(ROOT / "harness.toml", "local", "llama3.1:8b")
    assert config.model.provider == "openai_compatible"
    assert config.model.model == "llama3.1:8b"
    assert load_config(ROOT / "harness.toml").model.name == "claude"


def test_unknown_profile_is_an_error():
    with pytest.raises(ValueError, match="No model profile 'gpt'"):
        load_config(ROOT / "harness.toml", "gpt")


# metric-layer D-6: each question's expected value is its metric request on its own curated file.
def lake_config(curated_lake):
    root = next(iter(curated_lake.values())).parents[1]
    return replace(load_config(ROOT / "harness.toml"), lake_root=root)


def numbered_questions():
    """The golden questions that have [question.expected]; the others are marked unanswerable (cant-tell-answers)."""
    return [q for q in load_questions(ROOT / "evals/golden.toml") if "expected" in q]


def test_golden_expected_values_compute(curated_lake):
    config = lake_config(curated_lake)
    values = {q["id"]: expected_value(config, q) for q in numbered_questions()}
    assert values["emea-change"] < -20  # the planted March drop
    assert values["emea-driver"] < 0


# TC-040 / GD-001..GD-006: the figures the user accepted in golden-data.md, to the cent.
GOLDEN_DATA = {question_id: GOLDEN[case_id] for case_id, question_id in QUESTION_BY_CASE.items()}


def test_all_six_expected_values_equal_golden_data_to_the_cent(curated_lake):
    config = lake_config(curated_lake)
    questions = numbered_questions()
    assert {q["id"]: q["as_of"] for q in questions} == {
        question_id: CASES[case_id]["as_of"] for case_id, question_id in QUESTION_BY_CASE.items()}
    assert all("expected_sql" not in q for q in questions)
    assert {q["id"]: round(expected_value(config, q), 2) for q in questions} == GOLDEN_DATA


def test_a_pick_that_matches_no_single_row_is_an_error(curated_lake):
    question = {"id": "x", "as_of": "2026-05-14", "expected": {
        "metric": "net_revenue", "slice_by": ["channel"], "from": "2026-04-01", "to": "2026-04-30",
        "pick": {"column": "value", "row": {"channel": "carrier pigeon"}}}}
    with pytest.raises(ValueError, match="Question 'x': its pick matches 0 rows, not 1"):
        expected_value(lake_config(curated_lake), question)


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
