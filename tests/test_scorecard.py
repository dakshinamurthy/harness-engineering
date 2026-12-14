"""The scorecard file on its own: its name, the claim and the finish."""

import json
import re
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime

import pytest

from harness.config import ModelProfile
from harness.scorecard import RunRow, claim, code_version, finish, scorecard_path, summarise

STARTED = datetime(2026, 12, 6, 19, 30, 0)
SETUP = {"profile": {"name": "local"}, "repeat": 1, "question_ids": ["emea-march"]}
# The rows built here carry no outcome, so every count is zero (cant-tell-answers D-16).
NO_OUTCOME = {"correct": 0, "wrong_number": 0, "declined_rightly": 0, "declined_wrongly": 0, "failed": 0}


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
                                  "avg_input_tokens": None, "avg_output_tokens": None, "avg_seconds": 0.5,
                                  "outcomes": NO_OUTCOME}
    assert summary["per_question"]["emea-march"] == {"passed": 1, "total": 2, "pass_rate": 0.5, "avg_steps": 2.5,
                                                     "avg_input_tokens": None, "avg_output_tokens": None,
                                                     "avg_seconds": 0.3, "outcomes": NO_OUTCOME}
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


def fake_git(monkeypatch, outputs):
    """Replace git with canned results: `outputs` maps a git subcommand to (exit code, stdout) or an error to raise."""
    calls = []

    def run(command, **options):
        calls.append((command, options.get("cwd")))
        outcome = outputs[command[1]]
        if isinstance(outcome, Exception):
            raise outcome
        code, stdout = outcome
        if code and options.get("check"):
            raise subprocess.CalledProcessError(code, command)
        return subprocess.CompletedProcess(command, code, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    return calls


# TC-019
@pytest.mark.parametrize("status, dirty", [("", False), (" M harness/evals.py\n?? notes.txt\n", True)])
def test_code_version_gives_the_commit_and_whether_the_tree_has_changes(monkeypatch, tmp_path, status, dirty):
    calls = fake_git(monkeypatch, {"rev-parse": (0, "23e8971abc\n"), "status": (0, status)})
    assert code_version(tmp_path) == {"commit": "23e8971abc", "dirty": dirty}
    assert calls == [(["git", "rev-parse", "HEAD"], tmp_path), (["git", "status", "--porcelain", "--untracked-files=no"], tmp_path)]


# Review F3, with the real git binary on a scratch repository under tmp_path
@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_untracked_scorecard_is_not_dirty_but_an_edited_tracked_file_is(tmp_path):
    def git(*arguments):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *identity, *arguments], cwd=tmp_path, check=True, capture_output=True)

    tracked = tmp_path / "evals.py"
    tracked.write_text("one\n")
    git("init")
    git("add", "evals.py")
    git("commit", "--no-verify", "-m", "start")
    (tmp_path / "evals" / "results").mkdir(parents=True)
    (tmp_path / "evals" / "results" / "20261206-193000-local.json").write_text("{}")
    assert code_version(tmp_path)["dirty"] is False
    tracked.write_text("two\n")
    assert code_version(tmp_path)["dirty"] is True


# TC-019
@pytest.mark.parametrize("outputs", [
    {"rev-parse": (128, ""), "status": (128, "")},
    {"rev-parse": (0, "23e8971abc\n"), "status": (128, "")},
    {"rev-parse": FileNotFoundError("git"), "status": FileNotFoundError("git")},
])
def test_code_version_is_null_when_git_cannot_be_read(monkeypatch, tmp_path, outputs):
    fake_git(monkeypatch, outputs)
    assert code_version(tmp_path) == {"commit": None, "dirty": None}


# D8: only the two named git failures mean "no version"; anything else is a bug and stays visible
def test_code_version_lets_any_other_error_through(monkeypatch, tmp_path):
    fake_git(monkeypatch, {"rev-parse": PermissionError("no access")})
    with pytest.raises(PermissionError, match="no access"):
        code_version(tmp_path)


# metric-layer TC-008 (R-008, D-7): the setup says what the questions were answered from.
def test_setup_records_the_curated_data_source_and_each_questions_as_of(tmp_path):
    from harness.config import Config, Limits
    from harness.scorecard import SCHEMA_VERSION, setup_record

    config = Config(tmp_path, tmp_path / "warehouse.duckdb", Limits(), profile())
    dates = {"emea-march": "2026-05-14", "march-as-of-april": "2026-04-30"}
    setup = setup_record(config, list(dates), 1, dates)
    assert setup["data_source"] == "curated" and setup["as_of"] == dates
    assert setup["as_of"] is not dates and SCHEMA_VERSION == 1
    assert list(setup)[-2:] == ["data_source", "as_of"]


def test_a_scorecard_without_data_source_or_as_of_still_reads(tmp_path):
    from harness.compare import read_scorecard

    path = tmp_path / "old.json"
    setup = {**SETUP, "profile": {"name": "local", "model": "qwen2.5:14b"}, "graded_on": "headline_value"}
    claim(path, setup)
    finish(path, setup, [row()])
    card = read_scorecard(path)
    assert "data_source" not in card["setup"] and "as_of" not in card["setup"]
