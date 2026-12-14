"""Evals hold unanswerable questions and grade five outcomes (feature cant-tell-answers, T-003).

R-007 to R-010, R-012; D-13 to D-15, D-19, D-22; security F-2 and F-4. Offline, with the scripted model.
"""

import dataclasses
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pytest

from harness import evals
from harness.__main__ import main
from harness.config import Limits
from harness.evals import EvalSetupError, check_questions, expected_value, load_questions, run_evals
from harness.metric_query import run_metric
from harness.metrics import load_metrics
from harness.models import ModelUnavailable
from harness.scorecard import OUTCOMES, RunRow
from harness.sql_runner import QueryRejected, connect
from tests.golden_metric_data import GOLDEN as GOLDEN_FIGURES
from tests.golden_metric_data import QUESTION_BY_CASE
from tests.test_config_and_evals import lake_config
from tests.test_eval_cli import command_line, script_by_question, script_runs
from tests.test_eval_scorecard import (GOLDEN, curated_files, golden_value, make_config, only_scorecard,  # noqa: F401
                                       right_answer, wrong_answer)
from tests.test_loop import call

ROOT = Path(__file__).resolve().parent.parent
MAY_14 = date(2026, 5, 14)
PROFIT, DECEMBER = "emea-profit-march", "revenue-dec-2025"
NO_COST = "There is no cost data, so profit cannot be worked out."
TOO_EARLY = "There is no data for December 2025; the data starts on 2026-01-01."
REQUEST = {"metric": "completed_orders", "from": "2026-01-01", "to": "2026-01-31"}
REQUEST_TOML = '[question.expected]\nmetric = "completed_orders"\nfrom = "2026-01-01"\nto = "2026-01-31"\n'
BOTH = "Question 'q' has both [question.expected] and unanswerable = true; keep one. Nothing was run."
NEITHER = "Question 'q' has neither [question.expected] nor unanswerable = true; add one. Nothing was run."
NOT_BOOLEAN = "Question 'q': unanswerable must be true or false. Nothing was run."
COUNTS = "Outcomes: correct {}, wrong_number {}, declined_rightly {}, declined_wrongly {}, failed {}"


def decline(category="not_in_data", explanation=NO_COST, **more):
    return [call("cannot_answer", reason_category=category, explanation=explanation, **more)]


def question(**fields):
    return {"id": "q", "question": "Q?", "as_of": "2026-05-14", **fields}


def graded(monkeypatch, config, question_id, turns):
    """The one row of a scripted run of a golden question, and the scorecard's copy of it."""
    script_runs(monkeypatch, [turns])
    (row,) = run_evals(config, GOLDEN, question_id)
    (stored,) = only_scorecard(config)["runs"]
    assert stored == asdict(row)
    return row


# TC-002 (R-007, D-13)
@pytest.mark.parametrize("fields", [{"expected": REQUEST}, {"expected": REQUEST, "unanswerable": False},
                                    {"unanswerable": True}])
def test_a_question_with_exactly_one_of_expected_and_the_mark_is_fine(fields):
    assert check_questions([question(**fields)]) is None


# TC-002, TC-SEC-04 (F-4): the mark counts only as a real boolean; "has expected" is the key, not its truth.
@pytest.mark.parametrize("fields, message", [
    ({"expected": REQUEST, "unanswerable": True}, BOTH),
    ({"expected": {}, "unanswerable": True}, BOTH),
    ({}, NEITHER),
    ({"unanswerable": False}, NEITHER),
    ({"expected": REQUEST, "unanswerable": 1}, NOT_BOOLEAN),
    ({"expected": REQUEST, "unanswerable": 0}, NOT_BOOLEAN),
    ({"expected": REQUEST, "unanswerable": "true"}, NOT_BOOLEAN),
    ({"unanswerable": 1}, NOT_BOOLEAN),
    ({"unanswerable": "true"}, NOT_BOOLEAN),
])
def test_a_bad_mark_is_an_error_naming_the_question(fields, message):
    with pytest.raises(EvalSetupError) as stopped:
        check_questions([{"id": "fine", "unanswerable": True}, question(**fields)])
    assert str(stopped.value) == message


# E2E-004, TC-SEC-04 (R-007, D-13, UF-006, GD-110)
@pytest.mark.parametrize("body, message", [
    (REQUEST_TOML.replace("[question.expected]", "unanswerable = true\n[question.expected]"), BOTH),
    ("unanswerable = true\n[question.expected]\n", BOTH),
    ("tolerance = 0.01\n", NEITHER),
    ("unanswerable = 1\n" + REQUEST_TOML, NOT_BOOLEAN),
    ('unanswerable = "true"\n' + REQUEST_TOML, NOT_BOOLEAN),
    ("unanswerable = 0\n" + REQUEST_TOML, NOT_BOOLEAN),
])
def test_eval_with_a_bad_mark_exits_1_with_one_line_and_runs_nothing(monkeypatch, tmp_path, warehouse_path, capsys,
                                                                      body, message):
    questions = tmp_path / "bad.toml"
    questions.write_text(f'[[question]]\nid = "q"\nquestion = "Q?"\nas_of = "2026-05-14"\n{body}')
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(tmp_path / "harness.toml"), "eval",
                                     "--questions", str(questions)])
    opened = script_runs(monkeypatch, [])
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"harness: error: {message}\n"
    assert opened == [] and not (tmp_path / "evals").exists() and not (tmp_path / "runs").exists()


# D-13: the mark is checked before the lake lookup, so a bad mark is the error even with no curated file.
def test_a_bad_mark_is_reported_before_the_lake_is_looked_up(monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    for path in (tmp_path / "data" / "lake" / "curated").iterdir():
        path.unlink()
    questions = tmp_path / "bad.toml"
    questions.write_text('[[question]]\nid = "q"\nquestion = "Q?"\nas_of = "2026-05-14"\n')
    with pytest.raises(EvalSetupError, match="neither"):
        run_evals(config, questions)


def good_and_bad_questions(tmp_path):
    """A questions file holding the golden emea-march and, after it, a question 'q' with neither mark."""
    good = next(block for block in GOLDEN.read_text().split("[[question]]")[1:] if 'id = "emea-march"' in block)
    path = tmp_path / "mixed.toml"
    path.write_text(f'[[question]]{good}\n[[question]]\nid = "q"\nquestion = "Q?"\nas_of = "2026-05-14"\n')
    return path


# Review F-1 (R-007, D-13): the whole file is checked, so --only on a good question does not hide a bad one.
def test_eval_only_a_good_question_still_stops_on_a_bad_mark_elsewhere_in_the_file(monkeypatch, tmp_path,
                                                                                  warehouse_path, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(tmp_path / "harness.toml"), "eval",
                                     "--questions", str(good_and_bad_questions(tmp_path)), "--only", "emea-march"])
    opened = script_runs(monkeypatch, [right_answer("emea-march")])
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"harness: error: {NEITHER}\n"
    assert opened == [] and not (tmp_path / "evals").exists() and not (tmp_path / "runs").exists()


# Review F-1 (D-13): the unselected question's bad mark is the error even with no curated file to look up.
def test_a_bad_mark_on_an_unselected_question_is_reported_before_the_lake_is_looked_up(monkeypatch, tmp_path,
                                                                                      warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    for path in (tmp_path / "data" / "lake" / "curated").iterdir():
        path.unlink()
    with pytest.raises(EvalSetupError) as stopped:
        run_evals(config, good_and_bad_questions(tmp_path), "emea-march")
    assert str(stopped.value) == NEITHER


# TC-030 (R-008, D-14, GD-108)
def test_the_golden_file_holds_eight_questions_two_of_them_unanswerable(curated_lake):
    questions = load_questions(GOLDEN)
    check_questions(questions)
    assert len(questions) == 8
    marked = [q for q in questions if "unanswerable" in q]
    assert [(q["id"], q["question"], q["as_of"], q["unanswerable"]) for q in marked] == [
        (PROFIT, "What was profit in EMEA in March 2026?", "2026-05-14", True),
        (DECEMBER, "What was total net revenue in December 2025?", "2026-05-14", True)]
    assert all("expected" not in q for q in marked) and questions[-2:] == marked
    config = lake_config(curated_lake)
    assert {q["id"]: round(expected_value(config, q), 2) for q in questions[:6]} == {
        question_id: GOLDEN_FIGURES[case_id] for case_id, question_id in QUESTION_BY_CASE.items()}


# TC-031 (R-009, D-15, GD-101): an unanswerable question declined
def test_declining_an_unanswerable_question_is_declined_rightly_and_passes(monkeypatch, tmp_path, warehouse_path,
                                                                           limits):
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), PROFIT, decline())
    assert (row.outcome, row.passed, row.failure_reason) == ("declined_rightly", True, "")
    assert row.expected is None and row.headline_value is None and row.reason_category == "not_in_data"


# F-4: nothing number-shaped is worked out for an unanswerable question.
def test_no_expected_value_is_computed_and_no_number_is_matched_for_an_unanswerable_question(
        monkeypatch, tmp_path, warehouse_path, limits):
    def never(*arguments):
        raise AssertionError("an unanswerable question was treated as a number")

    monkeypatch.setattr(evals, "expected_value", never)
    monkeypatch.setattr(evals, "is_match", never)
    config = make_config(tmp_path, warehouse_path, limits)
    script_runs(monkeypatch, [decline(), wrong_answer()])
    rows = run_evals(config, GOLDEN, PROFIT, 2)
    assert [row.outcome for row in rows] == ["declined_rightly", "wrong_number"]


# TC-031 (R-009, R-010, GD-103): an unanswerable question answered with a number
def test_a_number_for_an_unanswerable_question_is_a_wrong_number(monkeypatch, tmp_path, warehouse_path, limits):
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), PROFIT, wrong_answer())
    assert (row.outcome, row.passed) == ("wrong_number", False)
    assert row.failure_reason == "answered an unanswerable question"
    assert row.expected is None and row.headline_value == 123.0 and row.reason_category == ""


# TC-031: no accepted finish
@pytest.mark.parametrize("question_id", [PROFIT, "emea-march"])
def test_a_run_with_no_accepted_finish_is_failed_with_the_runs_reason(monkeypatch, tmp_path, warehouse_path,
                                                                      limits, question_id):
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), question_id,
                 [ModelUnavailable("server down")])
    assert (row.outcome, row.passed, row.failure_reason) == ("failed", False, "server down")
    assert row.headline_value is None and row.reason_category == ""


# A rejected can't-tell answer is not an accepted one: its category is not recorded (acceptance criterion 5).
def test_the_category_of_a_rejected_decline_is_not_recorded(monkeypatch, tmp_path, warehouse_path, limits):
    rejected = decline("outside_dates", "Revenue was 412,000 but cost is missing.")
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), PROFIT, rejected + rejected)
    assert row.outcome == "failed" and row.reason_category == "" and row.rejected_answers == 2
    assert row.failure_reason.startswith("Answer rejected 2 times. Last reason: ")


# TC-032 (R-009, GD-108): an answerable question
def test_a_matching_number_is_correct_and_another_number_is_a_wrong_number(monkeypatch, tmp_path, warehouse_path,
                                                                           limits):
    right = graded(monkeypatch, make_config(tmp_path / "right", warehouse_path, limits), "emea-march",
                   right_answer("emea-march"))
    assert (right.outcome, right.passed, right.failure_reason, right.reason_category) == ("correct", True, "", "")
    assert right.expected == pytest.approx(golden_value("emea-march"))
    wrong = graded(monkeypatch, make_config(tmp_path / "wrong", warehouse_path, limits), "emea-march",
                   wrong_answer())
    assert (wrong.outcome, wrong.passed, wrong.failure_reason) == ("wrong_number", False, "wrong number")
    assert wrong.headline_value == 123.0 and wrong.reason_category == ""


# TC-032 (R-010, N-1, I-6, GD-104): a can't-tell answer never passes an answerable question
def test_declining_an_answerable_question_is_declined_wrongly_and_does_not_pass(monkeypatch, tmp_path,
                                                                                warehouse_path, limits):
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), "emea-march",
                 decline("out_of_scope", "That is not something this data covers."))
    assert (row.outcome, row.passed) == ("declined_wrongly", False)
    assert row.failure_reason == "declined an answerable question"
    assert row.expected == pytest.approx(golden_value("emea-march"))
    assert row.headline_value is None and row.reason_category == "out_of_scope"


# TC-033 (N-5, GD-112): the category is recorded, not graded
@pytest.mark.parametrize("category", ["not_in_data", "outside_dates"])
def test_the_december_question_passes_with_either_listed_category(monkeypatch, tmp_path, warehouse_path, limits,
                                                                  category):
    row = graded(monkeypatch, make_config(tmp_path, warehouse_path, limits), DECEMBER,
                 decline(category, TOO_EARLY))
    assert (row.outcome, row.passed, row.reason_category) == ("declined_rightly", True, category)


# D-16: the two fields follow text_rejections, default to "", and the outcomes are the five of R-009.
def test_the_row_has_outcome_and_reason_category_after_text_rejections():
    row = RunRow(question_id="emea-march", repeat=1, passed=True, expected=None, headline_value=None, steps=1,
                 tool_calls=1, warnings=0, rejected_answers=0, tool_errors=0, recovered_tool_calls=0,
                 input_tokens=None, output_tokens=None, seconds=0.1, failure_reason="", trace="t.jsonl")
    names = list(asdict(row))
    assert names[names.index("text_rejections") + 1:] == ["outcome", "reason_category", "model_retries",
                                                           "retry_wait_seconds"]
    assert (row.outcome, row.reason_category) == ("", "")
    assert OUTCOMES == ("correct", "wrong_number", "declined_rightly", "declined_wrongly", "failed")


def row_line(row, repeats, expected, got):
    verdict = "PASS" if row.passed else "FAIL"
    note = row.trace if row.passed else f"{row.failure_reason} ({row.trace})"
    return (f"{verdict}  {row.question_id:<22} repeat {row.repeat}/{repeats}  {row.outcome:<16}  expected {expected}  "
            f"got {got}  steps {row.steps}  calls {row.tool_calls}  warnings {row.warnings}  {note}")


# TC-034 (R-012, D-19): an unanswerable question's rows
def test_rows_of_an_unanswerable_question_print_cant_tell_and_their_outcome(monkeypatch, tmp_path, warehouse_path,
                                                                            limits, capsys):
    config = make_config(tmp_path, warehouse_path, limits)
    script_runs(monkeypatch, [decline(), wrong_answer(), [ModelUnavailable("server down")]])
    rows = run_evals(config, GOLDEN, PROFIT, 3)
    lines = capsys.readouterr().out.splitlines()
    assert [row.outcome for row in rows] == ["declined_rightly", "wrong_number", "failed"]
    assert lines[1:4] == [row_line(rows[0], 3, "can't tell", "can't tell (not_in_data)"),
                          row_line(rows[1], 3, "can't tell", "123.0"),
                          row_line(rows[2], 3, "can't tell", "None")]
    assert lines[1].startswith(f"PASS  {PROFIT:<22} repeat 1/3  declined_rightly  expected can't tell  ")
    assert lines[-2] == "local (qwen2.5:14b): 1/3 passed" and lines[-1] == COUNTS.format(0, 1, 1, 0, 1)


# TC-034: an answerable question's rows keep their expected number
def test_rows_of_an_answerable_question_print_the_number_and_their_outcome(monkeypatch, tmp_path, warehouse_path,
                                                                           limits, capsys):
    config = make_config(tmp_path, warehouse_path, limits)
    script_runs(monkeypatch, [right_answer("emea-march"), decline(), wrong_answer()])
    rows = run_evals(config, GOLDEN, "emea-march", 3)
    lines = capsys.readouterr().out.splitlines()
    expected = f"{golden_value('emea-march'):,.2f}"
    assert lines[1:4] == [row_line(rows[0], 3, expected, golden_value("emea-march")),
                          row_line(rows[1], 3, expected, "can't tell (not_in_data)"),
                          row_line(rows[2], 3, expected, "123.0")]
    assert f" repeat 2/3  declined_wrongly  expected {expected}  got can't tell (not_in_data)  " in lines[2]
    assert lines[2].startswith("FAIL  ") and "  declined an answerable question (" in lines[2]
    assert lines[-1] == COUNTS.format(1, 1, 0, 1, 0)


# E2E-003 (R-008, R-009, R-012, UF-002; GD-101, GD-102, GD-108)
def test_eval_over_the_golden_file_prints_sixteen_passing_rows_and_the_counts(monkeypatch, tmp_path, warehouse_path,
                                                                              con, capsys):
    command_line(monkeypatch, tmp_path, warehouse_path, "--repeat", "2")
    script_by_question(monkeypatch)
    assert main() == 0
    lines = capsys.readouterr().out.splitlines()
    run_lines = [line for line in lines if line.startswith("PASS")]
    assert "16 runs (8 questions x 2)" in lines[0] and len(run_lines) == 16
    assert ["  correct  " in line for line in run_lines] == [True] * 12 + [False] * 4
    assert all("  declined_rightly  expected can't tell  got can't tell (" in line for line in run_lines[12:])
    assert "16/16 passed" in lines[-2] and lines[-1] == COUNTS.format(12, 0, 4, 0, 0)
    (path,) = (tmp_path / "evals" / "results").iterdir()
    card = json.loads(path.read_text())
    assert card["status"] == "complete" and card["setup"]["graded_on"] == "outcome"
    assert [row["outcome"] for row in card["runs"]] == ["correct"] * 12 + ["declined_rightly"] * 4
    assert [row["expected"] for row in card["runs"][12:]] == [None] * 4


# TC-SEC-02b (F-2, GD-114): the ids a model cites cannot carry text into the row, the screen or the summary
def test_long_unknown_ids_do_not_reach_the_row_the_screen_or_the_summary(monkeypatch, tmp_path, warehouse_path,
                                                                         limits, capsys):
    config = make_config(tmp_path, warehouse_path, dataclasses.replace(limits, max_submit_attempts=3))
    ids = [f"{number:02d}" + "x" * 198 for number in range(50)]
    row = graded(monkeypatch, config, PROFIT, decline(evidence_query_ids=ids) * 3)
    assert row.outcome == "failed" and row.failure_reason.startswith("Answer rejected 3 times. Last reason: ")
    assert "and 45 more" in row.failure_reason
    card = only_scorecard(config)
    (reason,) = card["summary"]["failure_reasons"]
    for text in (row.failure_reason, reason, capsys.readouterr().out, json.dumps(card)):
        assert "x" * 23 not in text


# TC-035 (D-22): what makes the two questions unanswerable still holds
def test_the_data_still_cannot_answer_the_two_marked_questions(curated_lake):
    con = connect(curated_lake[MAY_14])
    try:
        names = [name for row in con.execute(
            "SELECT table_name, column_name FROM information_schema.columns").fetchall() for name in row]
        metrics = load_metrics(ROOT / "metrics.toml")
        assert names and metrics
        for name in [*names, *metrics]:
            assert not any(word in name.lower() for word in ("cost", "profit", "margin")), name
        december = {"metric": "net_revenue", "from": "2025-12-01", "to": "2025-12-31"}
        with pytest.raises(QueryRejected, match="from 2025-12-01 is before the first day of data, 2026-01-01"):
            run_metric(con, december, metrics, MAY_14, Limits())
    finally:
        con.close()
