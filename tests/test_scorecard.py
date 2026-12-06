"""The scorecard file on its own: its name, the claim and the finish."""

import json
import re
from dataclasses import replace
from datetime import datetime

import pytest

from harness.config import ModelProfile
from harness.scorecard import RunRow, claim, finish, scorecard_path, summarise

STARTED = datetime(2026, 12, 6, 19, 30, 0)
SETUP = {"profile": {"name": "local"}, "repeat": 1, "question_ids": ["emea-march"]}


def profile(name="local", model="qwen2.5:14b"):
    return ModelProfile(name=name, provider="openai_compatible", model=model)


def row():
    return RunRow(question_id="emea-march", repeat=1, passed=True, expected=399971.0, headline_value=399971.0,
                  steps=2, tool_calls=2, warnings=0, rejected_answers=0, tool_errors=0, recovered_tool_calls=0,
                  input_tokens=None, output_tokens=None, seconds=0.1, failure_reason="", trace="t-r1.jsonl")


# TC-SEC-003, with the seconds of amendment A1
def test_scorecard_name_carries_the_start_second_profile_and_model(tmp_path):
    assert scorecard_path(tmp_path, profile(), STARTED).name == "20261206-193000-local-qwen2.5-14b.json"


# TC-SEC-003
@pytest.mark.parametrize("name, model", [("local", "../x/y"), ("a/b", "qwen2.5:14b"), ("..", "/etc/passwd")])
def test_scorecard_name_cannot_leave_the_results_folder(tmp_path, name, model):
    path = scorecard_path(tmp_path, profile(name, model), STARTED)
    assert path.resolve().parent == tmp_path.resolve()
    assert re.fullmatch(r"[A-Za-z0-9.-]+", path.name)


# SC-002: a link planted under the scorecard's name must not carry the write elsewhere
def test_scorecard_path_that_resolves_outside_the_folder_is_refused(tmp_path):
    results, outside = tmp_path / "results", tmp_path / "outside"
    results.mkdir()
    outside.mkdir()
    (results / "20261206-193000-local-qwen2.5-14b.json").symlink_to(outside / "stolen.json")
    with pytest.raises(ValueError, match="outside"):
        scorecard_path(results, profile(), STARTED)
    assert list(outside.iterdir()) == []


# TC-015
def test_claim_creates_the_folder_and_an_incomplete_scorecard(tmp_path):
    path = tmp_path / "evals" / "results" / "card.json"
    claim(path, SETUP)
    claimed = json.loads(path.read_text())
    assert claimed["schema_version"] == 1 and claimed["status"] == "incomplete"
    assert datetime.fromisoformat(claimed["started_at"])
    assert claimed["setup"] == SETUP and "runs" not in claimed


# TC-015
def test_second_claim_raises_and_leaves_the_file_unchanged(tmp_path):
    path = tmp_path / "results" / "card.json"
    claim(path, SETUP)
    before = path.read_bytes()
    with pytest.raises(FileExistsError, match="card.json"):
        claim(path, {"profile": {"name": "other"}})
    assert path.read_bytes() == before


# TC-015
def test_finish_completes_the_claimed_file_and_leaves_nothing_else(tmp_path):
    path = tmp_path / "results" / "card.json"
    claim(path, SETUP)
    started_at = json.loads(path.read_text())["started_at"]
    finish(path, SETUP, [row()])
    finished = json.loads(path.read_text())
    assert finished["status"] == "complete" and finished["schema_version"] == 1
    assert finished["started_at"] == started_at and finished["setup"] == SETUP
    assert finished["runs"][0]["question_id"] == "emea-march" and finished["runs"][0]["input_tokens"] is None
    assert [item.name for item in path.parent.iterdir()] == ["card.json"]


def failed_row(question_id, reason, **fields):
    return replace(row(), question_id=question_id, passed=False, failure_reason=reason, **fields)


# TC-016
def test_summarise_counts_reasons_by_exact_text_and_has_null_token_averages_without_usage():
    rows = [replace(row(), steps=4, seconds=0.2), failed_row("emea-march", "server down", steps=1, seconds=0.4),
            failed_row("emea-change", "server down", steps=1, seconds=0.6),
            failed_row("emea-change", "Server down", steps=2, seconds=0.8)]
    summary = summarise(rows)
    assert summary["failure_reasons"] == {"server down": 2, "Server down": 1}
    assert summary["overall"] == {"passed": 1, "total": 4, "pass_rate": 0.25, "avg_steps": 2.0,
                                  "avg_input_tokens": None, "avg_output_tokens": None, "avg_seconds": 0.5}
    assert summary["per_question"]["emea-march"] == {"passed": 1, "total": 2, "pass_rate": 0.5, "avg_steps": 2.5,
                                                     "avg_input_tokens": None, "avg_output_tokens": None,
                                                     "avg_seconds": 0.3}
    assert summary["per_question"]["emea-change"]["passed"] == 0


# R-007: a row with tokens counts, a row without is skipped rather than read as 0
def test_summarise_averages_tokens_over_the_rows_that_reported_them():
    rows = [replace(row(), input_tokens=100, output_tokens=10), row(), replace(row(), input_tokens=400, output_tokens=30)]
    overall = summarise(rows)["overall"]
    assert (overall["avg_input_tokens"], overall["avg_output_tokens"]) == (250, 20)


# TC-015 gains the summary in T-004
def test_finish_writes_the_summary_of_its_rows(tmp_path):
    path = tmp_path / "results" / "card.json"
    claim(path, SETUP)
    rows = [row(), failed_row("emea-march", "wrong number")]
    finish(path, SETUP, rows)
    finished = json.loads(path.read_text())
    assert finished["summary"] == summarise(rows) and list(finished)[-2:] == ["runs", "summary"]
    assert finished["summary"]["overall"]["passed"] == 1 and finished["summary"]["failure_reasons"] == {"wrong number": 1}
