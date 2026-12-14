"""The scorecard counts the five outcomes; compare needs no change; the README says how
(feature cant-tell-answers, T-004).

R-011, R-014; D-16, D-17, D-18, D-23; N-3. Offline, with the scripted model.
"""

import dataclasses
import json
from pathlib import Path

import pytest

from harness.__main__ import main
from harness.evals import run_evals
from harness.models import ModelUnavailable
from harness.scorecard import OUTCOMES, summarise
from tests.test_compare import run
from tests.test_eval_cli import command_line, script_by_question, script_runs
from tests.test_eval_outcomes import DECEMBER, NO_COST, PROFIT, TOO_EARLY, decline
from tests.test_eval_scorecard import (GOLDEN, curated_files, make_config, only_scorecard,  # noqa: F401
                                       right_answer, wrong_answer)

ROOT = Path(__file__).resolve().parent.parent
FIGURE_NOT_CITED = "Revenue was 412,000 but cost is missing."
GRADED_DIFFERENTLY = ("harness: error: the two scorecards were graded differently "
                      "(graded_on: headline_value vs outcome)\n")


def counts(correct=0, wrong_number=0, declined_rightly=0, declined_wrongly=0, failed=0):
    return {"correct": correct, "wrong_number": wrong_number, "declined_rightly": declined_rightly,
            "declined_wrongly": declined_wrongly, "failed": failed}


def with_outcome(question_id, repeat, outcome):
    return run(question_id, repeat, passed=outcome in ("correct", "declined_rightly"), outcome=outcome)


def questions_file(tmp_path, *question_ids):
    """A questions file holding only these golden questions, in this order."""
    blocks = GOLDEN.read_text().split("[[question]]")[1:]
    wanted = [next(block for block in blocks if f'id = "{question_id}"' in block) for question_id in question_ids]
    path = tmp_path / "some.toml"
    path.write_text("".join("[[question]]" + block for block in wanted))
    return path


# TC-040 (R-011, D-16): all five keys, zeros included, in the order of OUTCOMES
def test_a_tally_counts_each_outcome_overall_and_per_question_with_zeros():
    rows = [with_outcome("emea-march", 1, "correct"), with_outcome("emea-march", 2, "correct"),
            with_outcome("emea-march", 3, "declined_wrongly"), with_outcome("completed-orders-jan", 1, "failed")]
    summary = summarise(rows)
    assert summary["overall"]["outcomes"] == counts(correct=2, declined_wrongly=1, failed=1)
    assert summary["per_question"]["emea-march"]["outcomes"] == counts(correct=2, declined_wrongly=1)
    assert summary["per_question"]["completed-orders-jan"]["outcomes"] == counts(failed=1)
    for tally in (summary["overall"], *summary["per_question"].values()):
        assert tuple(tally["outcomes"]) == OUTCOMES
        assert sum(tally["outcomes"].values()) == tally["total"]


# TC-040 (R-011, D-16, D-17, D-18; contract verified_means): one scripted eval holding all five outcomes
def test_a_mixed_scripted_eval_writes_all_five_counts_at_schema_version_1(monkeypatch, tmp_path, warehouse_path,
                                                                         con, limits):
    config = make_config(tmp_path, warehouse_path, limits)
    script_runs(monkeypatch, [right_answer("emea-march"), wrong_answer(), decline(),
                              decline(), [ModelUnavailable("server down")], wrong_answer()])
    rows = run_evals(config, questions_file(tmp_path, "emea-march", PROFIT), "", 3)
    card = only_scorecard(config)
    assert card["schema_version"] == 1 and card["setup"]["graded_on"] == "outcome"
    assert [row.outcome for row in rows] == ["correct", "wrong_number", "declined_wrongly",
                                             "declined_rightly", "failed", "wrong_number"]
    summary = card["summary"]
    assert summary["overall"]["outcomes"] == counts(1, 2, 1, 1, 1)
    assert summary["per_question"]["emea-march"]["outcomes"] == counts(correct=1, wrong_number=1, declined_wrongly=1)
    assert summary["per_question"][PROFIT]["outcomes"] == counts(wrong_number=1, declined_rightly=1, failed=1)
    for tally in (summary["overall"], *summary["per_question"].values()):
        assert list(tally["outcomes"]) == list(OUTCOMES) and sum(tally["outcomes"].values()) == tally["total"]
    assert summary["overall"]["passed"] == 2 and summary["overall"]["total"] == 6


# TC-041 (N-3, I-7; GD-112): the category is stored, the model's sentences are not
@pytest.mark.parametrize("category", ["not_in_data", "outside_dates"])
def test_the_scorecard_of_a_declined_run_holds_the_category_and_not_the_explanation(monkeypatch, tmp_path,
                                                                                    warehouse_path, limits, category):
    config = make_config(tmp_path, warehouse_path, limits)
    script_runs(monkeypatch, [decline(category, TOO_EARLY)])
    run_evals(config, GOLDEN, DECEMBER)
    card = only_scorecard(config)
    text = json.dumps(card)
    assert card["runs"][0]["reason_category"] == category and card["summary"]["overall"]["outcomes"] == counts(
        declined_rightly=1)
    assert TOO_EARLY not in text and "There is no data for December" not in text and "explanation" not in text


# TC-041 (N-3, I-7): rejected can't-tell answers up to the attempt limit leave none of their sentences behind
def test_the_scorecard_of_a_run_that_failed_on_rejected_declines_does_not_hold_their_explanations(
        monkeypatch, tmp_path, warehouse_path, limits):
    config = make_config(tmp_path, warehouse_path, dataclasses.replace(limits, max_submit_attempts=3))
    other = "Profit needs a cost of 77,000 that no table holds."
    script_runs(monkeypatch, [decline(explanation=FIGURE_NOT_CITED) + decline(explanation=other)
                              + decline(explanation=FIGURE_NOT_CITED)])
    (row,) = run_evals(config, GOLDEN, PROFIT)
    card = only_scorecard(config)
    text = json.dumps(card)
    assert row.outcome == "failed" and row.rejected_answers == 3
    assert card["summary"]["overall"]["outcomes"] == counts(failed=1)
    for sentence in (FIGURE_NOT_CITED, other, NO_COST, "but cost is missing", "that no table holds"):
        assert sentence not in text


def scripted_golden_scorecard(monkeypatch, folder, warehouse_path):
    """The scorecard of a scripted eval over the eight golden questions, written by `harness eval`."""
    folder.mkdir()
    command_line(monkeypatch, folder, warehouse_path)
    script_by_question(monkeypatch)
    assert main() == 0
    (path,) = (folder / "evals" / "results").iterdir()
    return path


def pre_feature_copy(path, target):
    """A hand-made scorecard as the code before this feature wrote it, over the same question ids."""
    card = json.loads(path.read_text())
    card["setup"]["graded_on"] = "headline_value"
    for row in card["runs"]:
        del row["outcome"], row["reason_category"]
        if row["expected"] is None:
            row["expected"] = row["headline_value"] = 1.0
    for tally in (card["summary"]["overall"], *card["summary"]["per_question"].values()):
        tally.pop("outcomes", None)
    target.write_text(json.dumps(card))
    return target


def compare_command(monkeypatch, capsys, old, new):
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(old), str(new)])
    capsys.readouterr()
    code = main()
    return code, capsys.readouterr()


# E2E-005 (R-011, D-17, D-18, I-9): compare is unchanged and still does the right thing
def test_compare_refuses_a_pre_feature_scorecard_and_compares_two_new_ones(monkeypatch, tmp_path, warehouse_path,
                                                                           con, capsys):
    new = scripted_golden_scorecard(monkeypatch, tmp_path / "first", warehouse_path)
    second = scripted_golden_scorecard(monkeypatch, tmp_path / "second", warehouse_path)
    old = pre_feature_copy(new, tmp_path / "old.json")
    card = json.loads(new.read_text())
    assert card["summary"]["overall"]["outcomes"] == counts(correct=6, declined_rightly=2)
    assert [row["expected"] for row in card["runs"][6:]] == [None, None]

    code, printed = compare_command(monkeypatch, capsys, old, new)
    assert (code, printed.out, printed.err) == (2, "", GRADED_DIFFERENTLY)

    code, printed = compare_command(monkeypatch, capsys, new, second)
    assert code == 0 and printed.err == ""
    for question_id in (PROFIT, DECEMBER):
        (line,) = [line for line in printed.out.splitlines() if line.startswith(question_id)]
        assert line.split()[1:3] == ["1/1", "1/1"]
    (overall,) = [line for line in printed.out.splitlines() if line.startswith("overall")]
    assert overall.split()[1:3] == ["8/8", "8/8"]


# R-014, D-23 (G-5)
def test_readme_names_cannot_answer_the_unanswerable_mark_and_the_five_outcomes():
    readme = (ROOT / "README.md").read_text()
    (tools,) = [line for line in readme.splitlines() if line.startswith("| Tools |")]
    assert "`submit_answer`" in tools and "`cannot_answer`" in tools
    for category in ("not_in_data", "outside_dates", "out_of_scope"):
        assert f"`{category}`" in readme
    evals = readme.split("Evals and scorecards:")[1].split("\n## ")[0]
    assert "`unanswerable = true`" in evals and "`cannot_answer`" in evals
    for outcome in OUTCOMES:
        assert f"`{outcome}`" in evals, outcome
    assert "`outcomes`" in evals and "`reason_category`" in evals
    (row,) = [line for line in readme.splitlines() if line.startswith("| Evals |")]
    assert "graded on the headline number" not in row and "five outcomes" in row
