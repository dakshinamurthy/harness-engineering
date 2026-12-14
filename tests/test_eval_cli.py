"""`harness eval --repeat N` with a scripted model: the runs, the printed lines and the summary."""

import json
import re
from datetime import date
from statistics import mean

import pytest

from harness.__main__ import main
from harness.evals import expected_value, load_questions, run_evals, with_as_of
from harness.lake import LakeError
from harness.models import ModelUnavailable
from tests.test_eval_scorecard import (GOLDEN, ROW_FIELDS, USAGE, curated_files, curated_project, golden_sql,
                                       golden_value, make_config, only_scorecard, results, right_answer,
                                       wrong_answer)
from tests.test_loop import ScriptedSession, call, submit


STEP_BUDGET = "Step budget of 8 used up without an accepted answer."
AVERAGES = {"avg_steps": "steps", "avg_input_tokens": "input_tokens", "avg_output_tokens": "output_tokens",
            "avg_seconds": "seconds"}


def script_runs(monkeypatch, scripts):
    """Give each run its own scripted turns, in order. Returns the list of sessions opened."""
    remaining, opened = list(scripts), []

    def open_scripted(*args):
        opened.append(ScriptedSession(remaining.pop(0)))
        return opened[-1]

    monkeypatch.setattr("harness.app.open_session", open_scripted)
    return opened


def script_by_question(monkeypatch):
    """Answer every golden question rightly, whichever is asked: the number, or a can't-tell answer for a
    question marked unanswerable. Returns the list of sessions opened."""
    answers = {question["question"]: cant_tell() if "unanswerable" in question else right_answer(question["id"])
               for question in load_questions(GOLDEN)}
    opened = []

    def open_scripted(profile, system, tools, question):
        opened.append(ScriptedSession(answers[question]))
        return opened[-1]

    monkeypatch.setattr("harness.app.open_session", open_scripted)
    return opened


def cant_tell():
    return [call("cannot_answer", reason_category="not_in_data", explanation="The data does not hold this.")]


def command_line(monkeypatch, tmp_path, warehouse_path, *eval_arguments):
    curated_project(tmp_path)
    config_file = tmp_path / "harness.toml"
    config_file.write_text(f'default_model = "local"\n[warehouse]\npath = "{warehouse_path}"\n'
                           '[models.local]\nprovider = "openai_compatible"\nmodel = "qwen2.5:14b"\n'
                           'api_key = "sk-test-SECRET"\n')
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "eval",
                                     "--questions", str(GOLDEN), *eval_arguments])


def two_questions(tmp_path):
    """A questions file holding only emea-march (A) and completed-orders-jan (B), copied from the golden file."""
    blocks = GOLDEN.read_text().split("[[question]]")[1:]
    wanted = [next(block for block in blocks if f'id = "{question_id}"' in block)
              for question_id in ("emea-march", "completed-orders-jan")]
    path = tmp_path / "two.toml"
    path.write_text("".join("[[question]]" + block for block in wanted))
    return path


def with_usage(turns):
    for turn in turns:
        turn.usage = dict(USAGE)
    return turns


def mean_of(rows, field):
    values = [row[field] for row in rows if row[field] is not None]
    return mean(values) if values else None


# TC-001 (E2E-001), GD-001 to GD-006: six golden questions since metric-layer Appendix B, and two unanswerable
# ones since cant-tell-answers (R-008), so sixteen rows
def test_repeat_two_over_the_golden_questions_writes_sixteen_passing_rows(monkeypatch, tmp_path, warehouse_path, con, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path, "--repeat", "2")
    opened = script_by_question(monkeypatch)
    assert main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert "16 runs" in lines[0] and "local" in lines[0] and "qwen2.5:14b" in lines[0]
    questions = load_questions(GOLDEN)
    run_lines = [line for line in lines if line.startswith("PASS")]
    assert len(run_lines) == 16 and len(opened) == 16
    for question in questions:
        assert [line for line in run_lines if f" {question['id']} " in line and "repeat 1/2" in line]
        assert [line for line in run_lines if f" {question['id']} " in line and "repeat 2/2" in line]
    (path,) = (tmp_path / "evals" / "results").iterdir()
    assert re.fullmatch(r"\d{8}-\d{6}-local-qwen2\.5-14b\.json", path.name)  # seconds: amendment A1
    assert str(path) in lines[-3] + lines[-2] + lines[-1] and "16/16" in lines[-2]
    assert lines[-1] == "Outcomes: correct 12, wrong_number 0, declined_rightly 4, declined_wrongly 0, failed 0"
    card = json.loads(path.read_text())
    assert card["status"] == "complete" and card["setup"]["repeat"] == 2
    assert [(row["question_id"], row["repeat"]) for row in card["runs"]] == [
        (question["id"], repeat) for question in questions for repeat in (1, 2)]
    unanswerable = {question["id"] for question in questions if "unanswerable" in question}
    assert len(unanswerable) == 2
    for row in card["runs"]:
        if row["question_id"] in unanswerable:
            assert row["expected"] is None
        else:
            # Computed by a metric request and by hand in another order, so only the last bits may differ.
            assert row["expected"] == pytest.approx(golden_value(row["question_id"]), rel=1e-12)
        assert row["passed"] is True and row["failure_reason"] == ""
    traces = sorted(item.name for item in (tmp_path / "runs").iterdir())
    assert traces == sorted(row["trace"] for row in card["runs"]) and len(set(traces)) == 16
    assert all(name.endswith(("-r1.jsonl", "-r2.jsonl")) for name in traces)
    assert card["summary"]["overall"]["passed"] == 16 and card["summary"]["failure_reasons"] == {}


# TC-002 (E2E-002)
@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5"])
def test_repeat_below_one_is_refused_before_anything_runs(monkeypatch, tmp_path, warehouse_path, capsys, value):
    command_line(monkeypatch, tmp_path, warehouse_path, "--repeat", value)
    opened = script_runs(monkeypatch, [])
    loaded = []
    monkeypatch.setattr("harness.__main__.load_config", lambda *args: loaded.append(args))
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 2 and "argument --repeat: " in capsys.readouterr().err
    assert opened == [] and loaded == [] and not (tmp_path / "evals").exists()


# TC-002 step 3: without the flag an eval is one run per question, as before
def test_repeat_defaults_to_one(monkeypatch, tmp_path, warehouse_path, con):
    command_line(monkeypatch, tmp_path, warehouse_path, "--only", "emea-march")
    opened = script_runs(monkeypatch, [right_answer("emea-march")])
    assert main() == 0
    card = json.loads(next((tmp_path / "evals" / "results").iterdir()).read_text())
    assert len(opened) == 1 and card["setup"]["repeat"] == 1 and [row["repeat"] for row in card["runs"]] == [1]


# TC-003 (E2E-003)
def test_unavailable_model_gives_failed_rows_and_the_eval_finishes(monkeypatch, tmp_path, warehouse_path, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path, "--only", "emea-march", "--repeat", "2")
    script_runs(monkeypatch, [[ModelUnavailable("server down")], [ModelUnavailable("server down")]])
    assert main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert len([line for line in lines if line.startswith("FAIL")]) == 2
    card = json.loads(next((tmp_path / "evals" / "results").iterdir()).read_text())
    assert card["status"] == "complete" and len(card["runs"]) == 2
    for row in card["runs"]:
        assert row["passed"] is False and row["failure_reason"] == "server down" and row["headline_value"] is None
    first, second = (row["trace"] for row in card["runs"])
    assert first != second and (tmp_path / "runs" / first).is_file() and (tmp_path / "runs" / second).is_file()
    overall = card["summary"]["overall"]
    assert (overall["passed"], overall["total"], overall["pass_rate"]) == (0, 2, 0.0)
    assert card["summary"]["failure_reasons"] == {"server down": 2}


# TC-005, GD-001, GD-002
def test_summary_agrees_with_the_rows_of_a_mixed_eval(monkeypatch, tmp_path, warehouse_path, con, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    right = right_answer("emea-march", USAGE)
    script_runs(monkeypatch, [right, right, [ModelUnavailable("server down")],
                              with_usage(wrong_answer()), with_usage(wrong_answer()),
                              with_usage([call("list_tables") for _ in range(8)])])
    rows = run_evals(config, two_questions(tmp_path), "", 3)
    card = only_scorecard(config)
    runs = card["runs"]
    assert len(rows) == 6 and all(list(row) == ROW_FIELDS for row in runs)
    assert [(row["question_id"], row["repeat"], row["passed"], row["failure_reason"]) for row in runs] == [
        ("emea-march", 1, True, ""), ("emea-march", 2, True, ""), ("emea-march", 3, False, "server down"),
        ("completed-orders-jan", 1, False, "wrong number"), ("completed-orders-jan", 2, False, "wrong number"),
        ("completed-orders-jan", 3, False, STEP_BUDGET)]
    assert [row["headline_value"] for row in runs[2:]] == [None, 123.0, 123.0, None]
    assert [row["steps"] for row in runs] == [2, 2, 1, 2, 2, 8]
    assert [row["input_tokens"] for row in runs] == [200, 200, None, 200, 200, 800]
    assert card["setup"]["question_ids"] == ["emea-march", "completed-orders-jan"] and card["setup"]["repeat"] == 3
    summary = card["summary"]
    assert list(summary) == ["overall", "per_question", "failure_reasons"]
    assert list(summary["per_question"]) == ["emea-march", "completed-orders-jan"]
    groups = [(summary["overall"], runs, 2, 6, 0.333), (summary["per_question"]["emea-march"], runs[:3], 2, 3, 0.667),
              (summary["per_question"]["completed-orders-jan"], runs[3:], 0, 3, 0.0)]
    for tally, group, passed, total, pass_rate in groups:
        assert list(tally) == ["passed", "total", "pass_rate", *AVERAGES, "outcomes"]
        assert (tally["passed"], tally["total"], tally["pass_rate"]) == (passed, total, pass_rate)
        for average, field in AVERAGES.items():
            assert tally[average] == pytest.approx(mean_of(group, field), abs=0.0006)
    assert summary["per_question"]["emea-march"]["avg_input_tokens"] == 200
    assert summary["overall"]["avg_input_tokens"] == 320 and summary["overall"]["avg_steps"] == 2.833
    assert summary["failure_reasons"] == {"wrong number": 2, "server down": 1, STEP_BUDGET: 1}


# TC-006, GD-001
def test_run_without_usage_has_null_tokens_and_is_left_out_of_token_averages(monkeypatch, tmp_path, warehouse_path, con, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    sql = golden_sql("emea-march")
    heavy = [call("run_sql", sql=sql, purpose="answer"), submit(golden_value("emea-march"))]
    for turn in heavy:
        turn.usage = {"input_tokens": 300, "output_tokens": 40}
    script_runs(monkeypatch, [right_answer("emea-march", USAGE), right_answer("emea-march"), heavy])
    rows = run_evals(config, GOLDEN, "emea-march", 3)
    assert all(row.passed for row in rows)
    card = only_scorecard(config)
    assert [(row["input_tokens"], row["output_tokens"]) for row in card["runs"]] == [(200, 20), (None, None), (600, 80)]
    overall = card["summary"]["overall"]
    assert (overall["avg_input_tokens"], overall["avg_output_tokens"]) == (400, 50)
    assert overall == card["summary"]["per_question"]["emea-march"] and overall["avg_steps"] == 2


# metric-layer TC-009 (D-4): a question's own as_of wins; the flag fills only the rest.
def test_own_as_of_wins_and_the_flag_fills_only_missing_dates():
    may, april = date(2026, 5, 14), date(2026, 4, 30)
    mixed = [{"id": "a", "as_of": "2026-04-30"}, {"id": "b"}]
    dated, ignored = with_as_of(mixed, may)
    assert [question["as_of"] for question in dated] == [april, may] and not ignored
    assert "as_of" not in mixed[1]
    dated, ignored = with_as_of(mixed, None)
    assert [question["as_of"] for question in dated] == [april, None] and not ignored
    dated, ignored = with_as_of([{"id": "a", "as_of": "2026-04-30"}], may)
    assert [question["as_of"] for question in dated] == [april] and ignored
    assert with_as_of([{"id": "a", "as_of": "2026-04-30"}], None)[1] is False


def test_a_question_whose_as_of_is_not_a_date_is_refused():
    with pytest.raises(LakeError, match="'2026-4-30' is not a date"):
        with_as_of([{"id": "a", "as_of": "2026-4-30"}], None)
    with pytest.raises(LakeError, match="Question 'a' has as_of 20260430"):
        with_as_of([{"id": "a", "as_of": 20260430}], None)


# metric-layer E2E-006 (R-011, D-4, GD-006)
def test_eval_as_of_flag_is_ignored_when_every_question_has_its_own_date(monkeypatch, tmp_path, warehouse_path, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path, "--as-of", "2026-05-14")
    script_by_question(monkeypatch)
    assert main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "--as-of 2026-05-14 ignored: every question has its own as_of."
    (path,) = (tmp_path / "evals" / "results").iterdir()
    setup = json.loads(path.read_text())["setup"]
    assert setup["data_source"] == "curated"
    assert setup["as_of"] == {question["id"]: question["as_of"] for question in load_questions(GOLDEN)}
    assert setup["as_of"]["march-as-of-april"] == "2026-04-30"
    (trace,) = (tmp_path / "runs").glob("*march-as-of-april-r1.jsonl")
    run_start = json.loads(trace.read_text().splitlines()[0])
    assert run_start["kind"] == "run_start" and run_start["as_of"] == "2026-04-30"


def test_eval_as_of_flag_dates_a_question_without_its_own(monkeypatch, tmp_path, warehouse_path, capsys):
    undated = tmp_path / "undated.toml"
    undated.write_text(two_questions(tmp_path).read_text().replace('as_of = "2026-05-14"\n', "", 1))
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(tmp_path / "harness.toml"), "eval", "--questions",
                                     str(undated), "--as-of", "2026-04-30", "--only", "emea-march"])
    script_runs(monkeypatch, [wrong_answer()])
    assert main() == 1
    assert "ignored" not in capsys.readouterr().out
    (path,) = (tmp_path / "evals" / "results").iterdir()
    card = json.loads(path.read_text())
    assert card["setup"]["as_of"] == {"emea-march": "2026-04-30"}
    (trace,) = (tmp_path / "runs").iterdir()
    assert json.loads(trace.read_text().splitlines()[0])["as_of"] == "2026-04-30"


# metric-layer E2E-007 (R-011, UF-002)
def test_eval_with_a_curated_file_missing_exits_1_naming_init_lake(monkeypatch, tmp_path, warehouse_path, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path)
    (tmp_path / "data" / "lake" / "curated" / "as_of=2026-04-30.duckdb").unlink()
    opened = script_runs(monkeypatch, [])
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.startswith("harness: error: No curated file for 2026-04-30 ")
    assert printed.err.endswith("Run: python -m harness init-lake --as-of 2026-04-30\n")
    assert opened == [] and not (tmp_path / "evals").exists() and not (tmp_path / "runs").exists()


# Review CR-2: an eval that cannot be set up stops with one line, before any scorecard, trace or session.
REQUEST = '[question.expected]\nmetric = "net_revenue"\nfrom = "2026-03-01"\nto = "2026-03-31"\n'
BAD_SETUPS = {
    "refused request": (REQUEST.replace('to = "2026-03-31"', 'to = "2026-06-30"'), 1,
                        "harness: error: Question 'q': its expected request was refused: to 2026-06-30 is after "
                        "the as-of date 2026-05-14"),
    "unknown pick column": (REQUEST + 'pick = { column = "percent_change" }\n', 1,
                            "harness: error: Question 'q': its pick names percent_change, not a column of the "
                            "result (value); nothing was run."),
    "empty pick cell": (REQUEST.replace('from = "2026-03-01"', 'from = "2026-01-01"').replace(
                            'to = "2026-03-31"', 'to = "2026-01-31"\nevery = "month"\ncompare = "previous"')
                        + 'pick = { column = "percent_change" }\n', 1,
                        "harness: error: Question 'q': its pick cell percent_change is empty; nothing was run."),
}


@pytest.mark.parametrize("name", list(BAD_SETUPS))
def test_an_eval_question_that_cannot_be_graded_stops_with_one_line(monkeypatch, tmp_path, warehouse_path, capsys,
                                                                     name):
    expected, code, message = BAD_SETUPS[name]
    questions = tmp_path / "bad.toml"
    questions.write_text(f'[[question]]\nid = "q"\nquestion = "Q?"\nas_of = "2026-05-14"\ntolerance = 0.01\n{expected}')
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(tmp_path / "harness.toml"), "eval",
                                     "--questions", str(questions)])
    opened = script_runs(monkeypatch, [])
    assert main() == code
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.count("\n") == 1 and printed.err.startswith(message)
    assert opened == [] and not (tmp_path / "evals").exists() and not (tmp_path / "runs").exists()


def test_eval_with_a_bad_metrics_file_exits_2_with_one_line(monkeypatch, tmp_path, warehouse_path, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path, "--only", "emea-march")
    (tmp_path / "metrics.toml").write_text('[net_revenue]\ntable = "nowhere"\n')
    opened = script_runs(monkeypatch, [])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.startswith("harness: error: ") and printed.err.count("\n") == 1
    assert "metrics.toml" in printed.err
    assert opened == [] and not (tmp_path / "evals").exists() and not (tmp_path / "runs").exists()
