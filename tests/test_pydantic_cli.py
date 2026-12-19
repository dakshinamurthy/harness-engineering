"""`python -m pydantic_agent` end to end, and evals through the second version (pydantic-agent T-005). Offline.

E2E-001 to E2E-008, TC-080, TC-089, TC-SEC-01b, TC-SEC-03b. Scorecards and traces land under `tmp_path`.
"""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from harness.__main__ import main as harness_main
from harness.config import load_config
from harness.evals import load_questions, run_evals
from pydantic_agent.app import PYDANTIC_AGENT
from tests.pydantic_support import (configure, connection_error, http_error, model_by_question, retried,
                                    run_command, scripted_model, tool_calls)
from tests.test_agent_as_of import APRIL_30, GD_001_VALUE, MAY_14, project
from tests.test_eval_cli import script_by_question, two_questions
from tests.test_eval_scorecard import GOLDEN, ROW_FIELDS, curated_files, golden_sql, golden_value  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
KEY = "sk-test-SECRET"
STAMP = " As of 2026-05-14."
TOTAL_SQL = {"sql": f"SELECT {GD_001_VALUE} AS net_revenue", "purpose": "total"}
DECLINE = {"reason_category": "not_in_data", "explanation": "There is no cost data."}
UNREACHABLE = "Can't reach http://localhost:11434/v1. Is the local server running?"
LOCAL_WITH_CREDENTIALS = ('provider = "openai_compatible"\nmodel = "m"\napi_key = "sk-test-SECRET"\n'
                          'base_url = "http://u:p@localhost:11434/v1"\n')
GEMINI = ('default_model = "gemini"\n[lake]\nroot = "lake"\n[models.gemini]\nprovider = "openai_compatible"\n'
          'model = "g"\napi_key_env = "GEMINI_API_KEY"\n')
# What a gateway that echoes the request could send back: the key, a screen-clearing sequence, and length.
HOSTILE_BODY = (f"echo {KEY} \x1b[2J " * 100)[:2000]
OUTCOME_COUNTS = "Outcomes: correct {}, wrong_number {}, declined_rightly {}, declined_wrongly {}, failed {}"


def answer(value=GD_001_VALUE, ids=("q1",)):
    return {"answer": "EMEA March net revenue.", "headline_value": value, "evidence_query_ids": list(ids),
            "caveats": []}


def right_turns(question_id):
    return [tool_calls(("run_sql", {"sql": golden_sql(question_id), "purpose": "answer"})),
            tool_calls(("submit_answer", answer(golden_value(question_id))))]


WRONG_TURNS = [tool_calls(("run_sql", {"sql": "SELECT CAST(123 AS DOUBLE) AS n", "purpose": "guess"})),
               tool_calls(("submit_answer", answer(123.0)))]
DECLINE_TURNS = [tool_calls(("cannot_answer", DECLINE))]
UNBACKED_TURN = tool_calls(("submit_answer", answer(5.0, ids=("q9",))))


def script(monkeypatch, turns):
    """Replace the second version's model with scripted turns for one run. Returns the scripted model."""
    model = scripted_model(turns)
    monkeypatch.setattr("pydantic_agent.app.open_model", retried(model))
    return model


def script_questions(monkeypatch, scripts):
    """Replace the model for an eval: `scripts` maps a golden question's id to its turns."""
    by_text = {question["question"]: scripts[question["id"]] for question in load_questions(GOLDEN)
               if question["id"] in scripts}
    monkeypatch.setattr("pydantic_agent.app.open_model", retried(model_by_question(by_text)))


def golden_scripts():
    return {question["id"]: DECLINE_TURNS if "unanswerable" in question else right_turns(question["id"])
            for question in load_questions(GOLDEN)}


def only_scorecard(root):
    (path,) = (root / "evals" / "results").iterdir()
    return json.loads(path.read_text())


# E2E-001 (R-001, R-005)
def test_e2e001_ask_prints_the_answer_its_date_and_the_trace_path(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    script(monkeypatch, [tool_calls(("run_sql", TOTAL_SQL)), tool_calls(("submit_answer", answer()))])
    assert run_command(monkeypatch, "--config", config_file, "ask", "EMEA March?", "--as-of", "2026-05-14") == 0
    lines = capsys.readouterr().out.splitlines()
    assert "EMEA March net revenue." + STAMP in lines
    assert any(line.startswith("Headline: ") and line.endswith("Evidence: q1") for line in lines)
    (trace_line,) = [line for line in lines if line.startswith("Trace: ")]
    trace = Path(trace_line.removeprefix("Trace: "))
    assert trace.is_file() and trace.parent == tmp_path / "runs"


# E2E-002 (R-006)
def test_e2e002_ask_prints_a_cant_tell_answer_with_no_headline(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    script(monkeypatch, [tool_calls(("list_tables", {})), DECLINE_TURNS[0]])
    assert run_command(monkeypatch, "--config", config_file, "ask", "Profit?", "--as-of", "2026-05-14") == 0
    out = capsys.readouterr().out
    assert "Can't tell (not_in_data): There is no cost data." + STAMP in out and "Headline:" not in out


# E2E-003 (R-007)
def test_e2e003_ask_exits_1_after_the_third_rejected_answer(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = configure(project(tmp_path, curated_lake), max_submit_attempts=3)
    model = script(monkeypatch, [UNBACKED_TURN] * 4)
    assert run_command(monkeypatch, "--config", config_file, "ask", "EMEA March?") == 1
    assert "No answer: Answer rejected 3 times. Last reason: " in capsys.readouterr().out
    assert len(model.requests) == 3


# E2E-004 (R-011, D-3, D-4)
def test_e2e004_eval_writes_a_scorecard_in_the_first_versions_format_marked_with_its_agent(
        monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake, days=(MAY_14, APRIL_30))
    script_questions(monkeypatch, golden_scripts())
    assert run_command(monkeypatch, "--config", config_file, "eval", "--repeat", "2", "--questions", GOLDEN) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "16 runs" in lines[0]
    assert len([line for line in lines if line.startswith("PASS")]) == 16
    assert lines[-1] == OUTCOME_COUNTS.format(12, 0, 4, 0, 0)
    card = only_scorecard(tmp_path)
    assert (card["status"], card["schema_version"], card["setup"]["agent"]) == ("complete", 1, "pydantic_agent")
    assert len(card["runs"]) == 16 and all(list(row) == ROW_FIELDS for row in card["runs"])
    assert sorted(item.name for item in (tmp_path / "runs").iterdir()) == sorted(row["trace"] for row in card["runs"])


# E2E-005 (R-012, D-16)
def test_e2e005_an_unreachable_model_leaves_a_complete_scorecard_of_sixteen_failed_rows(
        monkeypatch, tmp_path, curated_lake, capsys):
    config_file = configure(project(tmp_path, curated_lake, days=(MAY_14, APRIL_30)), LOCAL_WITH_CREDENTIALS)
    script_questions(monkeypatch, {question["id"]: [connection_error()] for question in load_questions(GOLDEN)})
    arguments = ("--config", config_file, "--model", "local", "eval", "--repeat", "2", "--questions", GOLDEN)
    assert run_command(monkeypatch, *arguments) == 1
    printed = capsys.readouterr()
    assert "Traceback" not in printed.err and printed.out.splitlines()[-1] == OUTCOME_COUNTS.format(0, 0, 0, 0, 16)
    card = only_scorecard(tmp_path)
    assert card["status"] == "complete" and len(card["runs"]) == 16
    assert {(row["outcome"], row["failure_reason"]) for row in card["runs"]} == {("failed", UNREACHABLE)}
    assert card["summary"]["failure_reasons"] == {UNREACHABLE: 16}


# E2E-006 (R-011, D-4)
def test_e2e006_compare_takes_one_scorecard_from_each_version_and_names_both_agents(
        monkeypatch, tmp_path, curated_lake, capsys):
    first, second = tmp_path / "first", tmp_path / "second"
    questions = two_questions(tmp_path)
    for folder in (first, second):
        folder.mkdir()
        project(folder, curated_lake)
    script_by_question(monkeypatch)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(first / "harness.toml"), "eval",
                                     "--questions", str(questions)])
    assert harness_main() == 0
    script_questions(monkeypatch, golden_scripts())
    assert run_command(monkeypatch, "--config", second / "harness.toml", "eval", "--questions", questions) == 0
    capsys.readouterr()
    (old,), (new,) = ((folder / "evals" / "results").iterdir() for folder in (first, second))
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(old), str(new)])
    assert harness_main() == 0
    out = capsys.readouterr().out
    assert "Notices" in out and "agent differs: harness → pydantic_agent" in out
    assert "emea-march" in out and "completed-orders-jan" in out


# E2E-007 (R-008, D-3)
def test_e2e007_an_unset_key_variable_is_one_error_line_before_any_model_is_built(monkeypatch, tmp_path,
                                                                                  curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    config_file.write_text(GEMINI)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    built = []
    monkeypatch.setattr("pydantic_agent.app.open_model", lambda *arguments: built.append(arguments))
    assert run_command(monkeypatch, "--config", config_file, "--model", "gemini", "ask", "q") == 2
    (line,) = capsys.readouterr().err.splitlines()
    assert line.startswith("pydantic_agent: error: Profile 'gemini' reads its API key from GEMINI_API_KEY")
    assert built == [] and not (tmp_path / "runs").exists()


# E2E-008 (R-001, D-1, D-3)
def test_e2e008_each_version_names_itself_in_its_usage_line(monkeypatch, capsys):
    assert run_command(monkeypatch, "--help") == 0
    second = capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["harness", "--help"])
    with pytest.raises(SystemExit) as stop:
        harness_main()
    first = capsys.readouterr().out
    assert stop.value.code == 0
    assert second.startswith("usage: pydantic_agent") and first.startswith("usage: harness")
    assert all(" ask " in text and " eval " in text for text in (first, second))
    # README difference 8: the shared command line brings the first version's other commands along.
    # dashboard joined the list with dashboard-tile T-001 (the user, 2026-12-18: "Yes, and for later commands too").
    assert "{init-data,init-lake,ask,eval,compare,dashboard,monitor}" in second


# TC-080 (R-011, D-3)
def test_tc080_run_evals_grades_the_five_outcomes_through_the_second_version(monkeypatch, tmp_path, curated_lake):
    config = load_config(configure(project(tmp_path, curated_lake), max_submit_attempts=3))
    runs = [("emea-march", right_turns("emea-march"), "correct", ""),
            ("emea-march", WRONG_TURNS, "wrong_number", "wrong number"),
            ("emea-profit-march", DECLINE_TURNS, "declined_rightly", ""),
            ("emea-march", DECLINE_TURNS, "declined_wrongly", "declined an answerable question"),
            ("emea-march", [UNBACKED_TURN] * 3, "failed", "Answer rejected 3 times. Last reason: ")]
    for question_id, turns, outcome, reason in runs:
        script_questions(monkeypatch, {question_id: turns})
        (row,) = run_evals(config, GOLDEN, question_id, version=PYDANTIC_AGENT)
        assert row.outcome == outcome and list(asdict(row)) == ROW_FIELDS
        assert row.failure_reason.startswith(reason) and bool(row.failure_reason) == bool(reason)
        assert (tmp_path / "runs" / row.trace).is_file()
        # One scorecard per second and profile: cleared so the next run of this test can claim its own.
        for path in (tmp_path / "evals" / "results").iterdir():
            path.unlink()


# TC-089 (D-1)
def test_tc089_the_package_holds_the_six_modules_of_the_design_each_within_300_lines():
    files = sorted((ROOT / "pydantic_agent").glob("*.py"))
    assert [path.stem for path in files] == ["__init__", "__main__", "app", "models", "run", "tools"]
    assert all(len(path.read_text().splitlines()) <= 300 for path in files)
    assert "main(PYDANTIC_AGENT)" in (ROOT / "pydantic_agent" / "__main__.py").read_text()


# TC-SEC-01b (F-1, N-4)
@pytest.mark.parametrize("turns", [[http_error(400, HOSTILE_BODY)], [http_error(500, HOSTILE_BODY)] * 4])
def test_tc_sec_01b_a_hostile_error_reaches_no_scorecard_field_and_no_printed_line(turns, monkeypatch, tmp_path,
                                                                                  curated_lake, capsys):
    config = load_config(project(tmp_path, curated_lake))
    script_questions(monkeypatch, {"emea-march": turns})
    (row,) = run_evals(config, GOLDEN, "emea-march", version=PYDANTIC_AGENT)
    card = only_scorecard(tmp_path)
    assert row.outcome == "failed" and "[key removed]" in row.failure_reason
    assert list(card["summary"]["failure_reasons"]) == [card["runs"][0]["failure_reason"]] == [row.failure_reason]
    written = json.dumps(card, ensure_ascii=False) + capsys.readouterr().out
    assert KEY not in written and "\x1b" not in written and "\\u001b" not in json.dumps(card)


# TC-SEC-03b (F-3)
def test_tc_sec_03b_arguments_that_are_not_an_object_still_leave_a_complete_scorecard(monkeypatch, tmp_path,
                                                                                    curated_lake):
    config = load_config(project(tmp_path, curated_lake))
    scripts = golden_scripts()
    scripts["emea-march"] = [tool_calls(("run_sql", "[]")), *right_turns("emea-march")]
    script_questions(monkeypatch, scripts)
    rows = run_evals(config, two_questions(tmp_path), version=PYDANTIC_AGENT)
    card = only_scorecard(tmp_path)
    assert card["status"] == "complete" and [row["question_id"] for row in card["runs"]] == [
        "emea-march", "completed-orders-jan"]
    assert [row.tool_errors for row in rows] == [1, 0] and [row.passed for row in rows] == [True, True]


# README difference 7: the framework skips a second finishing call in the same turn; it is not counted.
def test_a_second_finishing_call_in_the_same_turn_is_skipped_and_not_counted(monkeypatch, tmp_path, curated_lake):
    config = load_config(project(tmp_path, curated_lake))
    script(monkeypatch, [tool_calls(("cannot_answer", DECLINE), ("cannot_answer", {**DECLINE, "explanation": "Two."}))])
    result, _ = PYDANTIC_AGENT.ask(config, "Profit?", echo=False, as_of=MAY_14)
    assert (result.status, result.tool_calls, result.rejected_answers) == ("cannot_answer", 1, 0)
    assert result.answer["explanation"] == "There is no cost data." + STAMP
