"""Which agent version runs (feature pydantic-agent, T-001, design D-3 and D-4). Offline.

A fake version stands in for the second agent: `run_evals` and `main` must call its `ask` and
nothing of the first version's, and a scorecard must say which version wrote it.
"""

import ast
import json
import re
from datetime import date
from pathlib import Path

import pytest

from harness import app
from harness.__main__ import main
from harness.app import HARNESS, AgentVersion
from harness.compare import check_comparable, compare, read_scorecard
from harness.compare_text import render
from harness.evals import load_questions, run_evals
from harness.loop import RunResult
from harness.scorecard import setup_record
from tests.test_compare import edited, pair, with_setup
from tests.test_eval_scorecard import (GOLDEN, curated_files, golden_value, make_config, only_scorecard,  # noqa: F401
                                       results, right_answer, script)

HARNESS_FOLDER = Path(__file__).resolve().parents[1] / "harness"
PROFIT, DECEMBER = "emea-profit-march", "revenue-dec-2025"
DECLINED = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
SCORECARD_NAME = r"\d{8}-\d{6}-local-qwen2\.5-14b\.json"


def refuse(*args, **kwargs):
    raise AssertionError("the first version's model session must not be opened")


def canned_version(name, asked):
    """A version whose ask opens no model: emea-march answered right, the profit question declined, the rest failed."""
    questions = {question["question"]: question["id"] for question in load_questions(GOLDEN)}

    def ask(config, question, **options):
        asked.append((questions[question], options))
        trace = config.root / "runs" / f"{options['trace_label']}.jsonl"
        if questions[question] == "emea-march":
            answer = {"answer": "It was this.", "headline_value": golden_value("emea-march"),
                      "evidence_query_ids": ["q1"], "caveats": []}
            return RunResult("answered", answer=answer, steps=2), trace
        if questions[question] == PROFIT:
            return RunResult("cannot_answer", answer=dict(DECLINED), steps=1), trace
        return RunResult("failed", reason="The canned model gave up."), trace

    return AgentVersion(name, ask)


# TC-006
def test_harness_is_the_first_version_and_a_version_holds_a_name_and_an_ask():
    assert HARNESS.name == "harness" and HARNESS.ask is app.ask

    def other_ask():
        return None

    version = AgentVersion("x", other_ask)
    assert (version.name, version.ask) == ("x", other_ask)


# TC-007
def test_run_evals_runs_the_version_it_is_given_and_never_the_first_versions_model(
        monkeypatch, tmp_path, warehouse_path, limits):
    config, asked = make_config(tmp_path, warehouse_path, limits), []
    monkeypatch.setattr("harness.app.open_session", refuse)
    rows = run_evals(config, GOLDEN, version=canned_version("other", asked))
    outcomes = {row.question_id: row.outcome for row in rows}
    assert outcomes["emea-march"] == "correct" and outcomes[PROFIT] == "declined_rightly"
    assert outcomes[DECEMBER] == "failed" and len(rows) == len(load_questions(GOLDEN)) == len(asked)
    failed = next(row for row in rows if row.question_id == DECEMBER)
    assert failed.failure_reason == "The canned model gave up." and failed.trace == f"{DECEMBER}-r1.jsonl"
    for question_id, options in asked:
        assert options["echo"] is False and options["trace_label"] == f"{question_id}-r1"
        assert isinstance(options["as_of"], date) and set(options) == {"echo", "trace_label", "as_of"}
    assert dict(asked)["emea-march"]["as_of"] == date(2026, 5, 14)


# TC-007: keyword-only, so a sixth positional argument cannot be mistaken for one of the first five.
def test_run_evals_refuses_the_version_as_a_sixth_positional_argument(tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    with pytest.raises(TypeError):
        run_evals(config, GOLDEN, "emea-march", 1, None, HARNESS)
    assert results(config) == []


# TC-008
def test_a_scorecard_names_the_version_that_wrote_it(monkeypatch, tmp_path, warehouse_path, limits):
    first = make_config(tmp_path / "first", warehouse_path, limits)
    script(monkeypatch, right_answer("emea-march"))
    run_evals(first, GOLDEN, "emea-march")
    second = make_config(tmp_path / "second", warehouse_path, limits)
    run_evals(second, GOLDEN, "emea-march", version=canned_version("other", []))
    cards = {"harness": only_scorecard(first), "other": only_scorecard(second)}
    for name, card in cards.items():
        assert card["setup"]["agent"] == name and card["schema_version"] == 1 and card["status"] == "complete"
    assert set(cards["other"]["setup"]) == {*cards["harness"]["setup"]}
    for config in (first, second):
        (path,) = results(config)
        assert re.fullmatch(SCORECARD_NAME, path.name)


# TC-008: setup_record is pinned by tests/test_scorecard.py; run_evals adds the key.
def test_setup_record_itself_has_no_agent_key(tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    assert "agent" not in setup_record(config, ["emea-march"], 1, {"emea-march": "2026-05-14"})


def config_file(tmp_path, key_line='api_key = "sk-test-SECRET"'):
    path = tmp_path / "harness.toml"
    path.write_text(f'default_model = "local"\n[models.local]\nprovider = "openai_compatible"\nmodel = "m"\n{key_line}\n')
    return path


def answering_version(asked, tmp_path):
    def ask(config, question, **options):
        asked.append((question, options))
        answer = {"answer": "Forty-two. As of 2026-05-14.", "headline_value": 42.0, "evidence_query_ids": ["q1"],
                  "caveats": [], "as_of": "2026-05-14"}
        return RunResult("answered", answer=answer, steps=2, tool_calls=2), tmp_path / "runs" / "trace.jsonl"

    return AgentVersion("pydantic_agent", ask)


# TC-009
def test_main_names_its_version_in_the_usage_line(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("sys.argv", ["anything", "--help"])
    with pytest.raises(SystemExit) as stopped:
        main(version=answering_version([], tmp_path))
    assert stopped.value.code == 0 and capsys.readouterr().out.startswith("usage: pydantic_agent ")
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().out.startswith("usage: harness ")


# TC-009
def test_main_names_its_version_in_the_one_line_key_error(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("UNSET_TEST_API_KEY", raising=False)
    path = config_file(tmp_path, 'api_key_env = "UNSET_TEST_API_KEY"')
    monkeypatch.setattr("sys.argv", ["anything", "--config", str(path), "ask", "q"])
    asked = []
    message = ("error: Profile 'local' reads its API key from UNSET_TEST_API_KEY, which is not set. "
               "Export it in your shell; do not put the key in harness.toml.\n")
    assert main(version=answering_version(asked, tmp_path)) == 2
    assert capsys.readouterr().err == f"pydantic_agent: {message}" and asked == []
    assert main() == 2
    assert capsys.readouterr().err == f"harness: {message}"


# TC-009
def test_main_asks_the_version_it_is_given_and_prints_its_result(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("harness.app.open_session", refuse)
    monkeypatch.setattr("sys.argv", ["anything", "--config", str(config_file(tmp_path)), "ask", "q"])
    asked = []
    assert main(version=answering_version(asked, tmp_path)) == 0
    ((question, options),) = asked
    assert question == "q" and options == {"as_of": None}
    printed = capsys.readouterr().out
    assert "Forty-two. As of 2026-05-14." in printed and "Headline: 42.0" in printed
    assert f"Trace: {tmp_path / 'runs' / 'trace.jsonl'}" in printed


# TC-009: every one-line error of a command names the version, not only the key error.
@pytest.mark.parametrize("command", [["ask", "q", "--as-of", "soon"], ["eval", "--as-of", "soon"],
                                     ["init-lake", "--as-of", "soon"], ["compare", "no-old.json", "no-new.json"]])
def test_every_one_line_error_names_the_version(monkeypatch, tmp_path, capsys, command):
    monkeypatch.setattr("sys.argv", ["anything", "--config", str(config_file(tmp_path)), *command])
    assert main(version=answering_version([], tmp_path)) in (1, 2)
    error = capsys.readouterr().err
    assert error.startswith("pydantic_agent: error: ") and error.count("\n") == 1
    assert main() in (1, 2)
    assert capsys.readouterr().err.startswith("harness: error: ")


def agent_pair(folder, old_agent, new_agent):
    """Two comparable scorecards; None leaves the key out, as a scorecard from before this feature has it."""
    old, new = pair(folder)
    for path, agent in ((old, old_agent), (new, new_agent)):
        if agent is not None:
            edited(path, with_setup("agent", agent))
    return read_scorecard(old), read_scorecard(new)


def agent_notices(old, new):
    return [notice for notice in compare(old, new)["notices"] if notice["field"] == "agent"]


# TC-010
@pytest.mark.parametrize("old_agent, new_agent, notices", [
    ("harness", "pydantic_agent", [{"kind": "differs", "field": "agent", "old": "harness", "new": "pydantic_agent"}]),
    (None, "harness", []),
    (None, "pydantic_agent", [{"kind": "differs", "field": "agent", "old": "harness", "new": "pydantic_agent"}]),
])
def test_compare_gives_one_notice_when_the_two_scorecards_differ_on_agent(tmp_path, old_agent, new_agent, notices):
    old, new = agent_pair(tmp_path, old_agent, new_agent)
    check_comparable(old, new)
    assert agent_notices(old, new) == notices
    assert ("agent differs: harness → pydantic_agent" in render(compare(old, new))) == bool(notices)


def imported_roots(path):
    """The top-level package of every import in a file."""
    roots = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        if isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


# TC-011: the dependency runs one way, from the second version to the harness.
def test_nothing_under_harness_imports_the_second_version_or_its_framework():
    files = sorted(HARNESS_FOLDER.rglob("*.py"))
    assert len(files) > 20
    for path in files:
        assert not imported_roots(path) & {"pydantic_agent", "pydantic_ai"}, path.name
