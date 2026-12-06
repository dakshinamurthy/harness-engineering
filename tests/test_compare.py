"""`harness compare old new`: the data it works out, the text it prints, and that it needs no config, key or git."""

import json
import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from harness import compare as compare_module
from harness.__main__ import main
from harness.compare import CompareError, check_comparable, compare, read_scorecard, render
from harness.scorecard import RunRow, claim, finish

PROFILE = {"name": "gemini", "provider": "openai_compatible", "model": "gemini-4-hydrogen", "effort": "",
           "max_tokens": 16000, "fallbacks": [], "recover_text_tool_calls": False,
           "base_url": "https://example.invalid/v1/"}
LIMITS = {"max_steps": 20, "max_tool_errors": 6, "max_submit_attempts": 3, "query_timeout_seconds": 10,
          "max_rows_fetched": 10000, "preview_rows": 20}
EXPECTED = {"emea-march": 399971.0, "completed-orders-jan": 1042.0}
VERDICT_WORDS = ("regression", "regressed", "improved", "improvement", "better", "worse", "significant")
CAUTION = "Differences this small can come from run-to-run variation alone."


def setup_of(question_ids, repeat):
    """A hand-built setup with all six keys; setup_record is avoided because it runs git (D5)."""
    return {"profile": dict(PROFILE), "limits": dict(LIMITS), "repeat": repeat, "question_ids": list(question_ids),
            "graded_on": "headline_value", "code": {"commit": "fba7756", "dirty": False}}


def run(question_id, repeat, passed=True, **fields):
    row = RunRow(question_id=question_id, repeat=repeat, passed=passed, expected=EXPECTED[question_id],
                 headline_value=EXPECTED[question_id] if passed else 123.0, steps=2, tool_calls=2, warnings=0,
                 rejected_answers=0, tool_errors=0, recovered_tool_calls=0, input_tokens=None, output_tokens=None,
                 seconds=0.1, failure_reason="" if passed else "wrong number", trace=f"{question_id}-r{repeat}.jsonl")
    return replace(row, **fields)


def write_scorecard(path, rows):
    """A complete scorecard written by the real writer; question_ids follow the order of the rows."""
    record = setup_of(dict.fromkeys(row.question_id for row in rows), max(row.repeat for row in rows))
    claim(path, record)
    finish(path, record, rows)
    return path


def pair(folder):
    """Old and new over two questions, new in the other order. emea-march: 1/2, avg steps 4.0 → 2/2, 3.0."""
    old = write_scorecard(folder / "old.json", [
        run("emea-march", 1, steps=5, input_tokens=200, output_tokens=20, seconds=0.2),
        run("emea-march", 2, passed=False, steps=3, input_tokens=400, output_tokens=40, seconds=0.4),
        run("completed-orders-jan", 1, input_tokens=100, output_tokens=10),
        run("completed-orders-jan", 2, input_tokens=100, output_tokens=10)])
    new = write_scorecard(folder / "new.json", [
        run("completed-orders-jan", 1, input_tokens=100, output_tokens=10),
        run("completed-orders-jan", 2, passed=False, steps=4, input_tokens=100, output_tokens=10, seconds=0.3),
        run("emea-march", 1, steps=3, input_tokens=100, output_tokens=10, seconds=0.5),
        run("emea-march", 2, steps=3, input_tokens=300, output_tokens=30, seconds=0.5)])
    return old, new


def compared(old, new):
    return compare(read_scorecard(old), read_scorecard(new))


def line_of(text, label):
    (line,) = [line for line in text.splitlines() if line.startswith(label + " ")]
    return line


def refuse(*args, **kwargs):
    raise AssertionError("compare must not get here")


def snapshot(folder):
    return {item.name: item.read_bytes() for item in folder.iterdir()}


# TC-001
def test_compare_gives_passes_changes_and_differences_per_question_in_olds_order(tmp_path):
    old, new = pair(tmp_path)
    first, second = read_scorecard(old), read_scorecard(new)
    assert second["setup"]["question_ids"] == ["completed-orders-jan", "emea-march"]
    comparison = compare(first, second)
    assert [line["question"] for line in comparison["questions"]] == ["emea-march", "completed-orders-jan"]
    march, orders = comparison["questions"]
    assert march["passed"] == {"old": (1, 2), "new": (2, 2), "change": 50.0}
    assert march["steps"] == {"old": 4.0, "new": 3.0, "diff": -1.0}
    assert march["input_tokens"] == {"old": 300.0, "new": 200.0, "diff": -100.0}
    assert march["output_tokens"] == {"old": 30.0, "new": 20.0, "diff": -10.0}
    assert march["seconds"] == {"old": 0.3, "new": 0.5, "diff": 0.2}
    assert orders["passed"] == {"old": (2, 2), "new": (1, 2), "change": -50.0}
    assert orders["steps"] == {"old": 2.0, "new": 3.0, "diff": 1.0}
    overall = comparison["overall"]
    assert overall["question"] == "overall"
    assert overall["passed"] == {"old": (3, 4), "new": (3, 4), "change": 0.0}
    assert overall["input_tokens"] == {"old": 200.0, "new": 150.0, "diff": -50.0}
    for side, card in (("old", first), ("new", second)):
        summary = card["summary"]["overall"]
        assert overall["passed"][side] == (summary["passed"], summary["total"])
        for figure in ("steps", "input_tokens", "output_tokens", "seconds"):
            assert overall[figure][side] == summary[f"avg_{figure}"]
    assert comparison["old"] == {"file": str(old), "profile": "gemini", "model": "gemini-4-hydrogen", "repeat": 2}
    assert comparison["new"]["file"] == str(new)


# P-5: the change comes from the counts; the stored pass_rate (0.333, 0.667) would give -33.4
def test_change_in_points_is_worked_out_from_the_counts(tmp_path):
    old = write_scorecard(tmp_path / "old.json", [run("emea-march", 1), run("emea-march", 2),
                                                  run("emea-march", 3, passed=False)])
    new = write_scorecard(tmp_path / "new.json", [run("emea-march", 1), run("emea-march", 2, passed=False),
                                                  run("emea-march", 3, passed=False)])
    comparison = compared(old, new)
    assert comparison["overall"]["passed"] == {"old": (2, 3), "new": (1, 3), "change": -33.3}
    assert "-33.3 pt" in line_of(render(comparison), "emea-march")


# TC-002
def test_compare_command_prints_the_table_with_no_config_file_and_writes_nothing(monkeypatch, tmp_path, capsys):
    pair(tmp_path)
    monkeypatch.chdir(tmp_path)
    before = snapshot(tmp_path)
    monkeypatch.setattr("sys.argv", ["harness", "compare", "old.json", "new.json"])
    assert main() == 0
    printed = capsys.readouterr()
    assert printed.err == ""
    assert "old: old.json" in printed.out and "new: new.json" in printed.out
    assert "gemini / gemini-4-hydrogen" in printed.out
    cells = line_of(printed.out, "emea-march").split()
    assert cells[:8] == ["emea-march", "1/2", "2/2", "+50.0", "pt", "4.0", "3.0", "-1.0"]
    assert cells[8:] == ["300", "200", "-100", "30", "20", "-10", "0.3", "0.5", "+0.2"]
    assert line_of(printed.out, "overall").split()[:5] == ["overall", "3/4", "3/4", "0.0", "pt"]
    lines = printed.out.splitlines()
    assert lines.index(line_of(printed.out, "emea-march")) < lines.index(line_of(printed.out, "completed-orders-jan"))
    assert snapshot(tmp_path) == before and sorted(before) == ["new.json", "old.json"]


# TC-003
@pytest.mark.parametrize("config_text, global_options", [
    (None, []),
    ('default_model = "keyed"\n[models.keyed]\nprovider = "openai_compatible"\nmodel = "m"\n'
     'api_key_env = "COMPARE_TEST_UNSET_KEY"\n', ["--config", "harness.toml"]),
    (None, ["--model", "nosuch", "--model-id", "x"]),
])
def test_compare_command_loads_no_config_and_runs_no_git(monkeypatch, tmp_path, capsys, config_text, global_options):
    pair(tmp_path)
    if config_text:
        (tmp_path / "harness.toml").write_text(config_text)
    monkeypatch.delenv("COMPARE_TEST_UNSET_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("harness.__main__.load_config", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr("sys.argv", ["harness", *global_options, "compare", "old.json", "new.json"])
    assert main() == 0
    printed = capsys.readouterr()
    assert printed.err == "" and "1/2" in line_of(printed.out, "emea-march")
    assert printed.out.splitlines()[-1].endswith(CAUTION)


# TC-004 (P-4: the proof sits below main(), because argparse reads the environment itself)
def test_the_four_steps_read_no_environment_variable(monkeypatch, tmp_path):
    old, new = pair(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(os.environ, "get", refuse)
        patch.setattr(os, "getenv", refuse)
        first, second = read_scorecard(old), read_scorecard(new)
        check_comparable(first, second)
        text = render(compare(first, second))
    assert "1/2" in line_of(text, "emea-march") and text.splitlines()[-1].endswith(CAUTION)
    source = Path(compare_module.__file__).read_text()
    for name in ("os", "subprocess", "environ", "load_config"):
        assert not re.search(rf"\b{name}\b", source), name


# TC-005
def test_the_same_file_twice_shows_no_change(monkeypatch, tmp_path, capsys):
    old, _ = pair(tmp_path)
    comparison = compared(old, old)
    assert len(comparison["questions"]) == 2
    for line in [*comparison["questions"], comparison["overall"]]:
        assert line["passed"]["change"] == 0.0 and line["passed"]["old"] == line["passed"]["new"]
        assert [line[figure]["diff"] for figure in ("steps", "input_tokens", "output_tokens", "seconds")] == [0.0] * 4
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(old), str(old)])
    assert main() == 0
    assert line_of(capsys.readouterr().out, "emea-march").split()[1:] == [
        "1/2", "1/2", "0.0", "pt", "4.0", "4.0", "0.0", "300", "300", "0", "30", "30", "0", "0.3", "0.3", "0.0"]


# TC-006
def test_a_null_token_average_is_none_in_the_data_and_n_a_in_the_text(tmp_path):
    without_usage = write_scorecard(tmp_path / "old.json", [run("emea-march", 1), run("emea-march", 2)])
    with_input = write_scorecard(tmp_path / "new.json", [run("emea-march", 1, input_tokens=1000),
                                                         run("emea-march", 2, input_tokens=1400)])
    comparison = compared(without_usage, with_input)
    for line in (comparison["questions"][0], comparison["overall"]):
        assert line["input_tokens"] == {"old": None, "new": 1200.0, "diff": None}
        assert line["output_tokens"] == {"old": None, "new": None, "diff": None}
    text = render(comparison)
    for label in ("emea-march", "overall"):
        cells = line_of(text, label).split()
        assert cells[8:11] == ["n/a", "1,200", "n/a"] and cells[11:14] == ["n/a", "n/a", "n/a"]
    reversed_cells = line_of(render(compared(with_input, without_usage)), "emea-march").split()
    assert reversed_cells[8:11] == ["1,200", "n/a", "n/a"]


# TC-007
def test_text_judges_no_difference_and_ends_with_the_caution_line(monkeypatch, tmp_path):
    pair(tmp_path)
    write_scorecard(tmp_path / "three.json", [run("emea-march", repeat) for repeat in (1, 2, 3)])
    write_scorecard(tmp_path / "two.json", [run("emea-march", 1), run("emea-march", 2, passed=False)])
    monkeypatch.chdir(tmp_path)  # relative names keep the test's own folder name out of the text
    same_repeat, fewer_passes = render(compared("old.json", "new.json")), render(compared("three.json", "two.json"))
    assert line_of(fewer_passes, "emea-march").split()[1:5] == ["3/3", "1/2", "-50.0", "pt"]
    for text in (same_repeat, fewer_passes):
        for word in VERDICT_WORDS:
            assert word not in text.lower()
    assert same_repeat.splitlines()[-1] == f"2 runs per question on each side. {CAUTION}"
    assert fewer_passes.splitlines()[-1] == f"3 runs per question in old, 2 in new. {CAUTION}"
    assert "old: three.json" in fewer_passes and "3 runs per question" in fewer_passes.splitlines()[1]
    assert "2 runs per question" in fewer_passes.splitlines()[2]


# TC-008
def test_compare_with_one_path_is_a_parser_error_before_the_config(monkeypatch, tmp_path, capsys):
    old, _ = pair(tmp_path)
    loaded = []
    monkeypatch.setattr("harness.__main__.load_config", lambda *args: loaded.append(args))
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(old)])
    with pytest.raises(SystemExit) as stopped:
        main()
    printed = capsys.readouterr()
    assert stopped.value.code == 2 and printed.out == "" and loaded == []
    assert "usage: harness compare" in printed.err and "the following arguments are required: new" in printed.err


def edited(path, change):
    """The scorecard at path after change(card) edited it by hand (D5)."""
    card = json.loads(path.read_text())
    change(card)
    path.write_text(json.dumps(card))
    return path


def unfinished(path):
    """A scorecard that was claimed and never finished, as an eval that stopped early leaves it."""
    claim(path, setup_of(["emea-march"], 2))
    return path


def refusal(*paths):
    """The message read_scorecard and check_comparable refuse these files with."""
    with pytest.raises(CompareError) as refused:
        check_comparable(*[read_scorecard(path) for path in paths])
    assert isinstance(refused.value, ValueError)
    return str(refused.value)


def become_a_folder(path):
    path.unlink()
    path.mkdir()


def with_expected(question_id, expected):
    def change(card):
        for row in card["runs"]:
            if row["question_id"] == question_id:
                row["expected"] = expected
    return change


def with_setup(key, value):
    return lambda card: card["setup"].update({key: value})


UNREADABLE = [
    ("missing", lambda path: path.unlink(), "not found"),
    ("a folder", become_a_folder, "is not a scorecard (cannot be read)"),
    ("not JSON", lambda path: path.write_text("TOKEN=do-not-print\n"), "is not a scorecard (not valid JSON)"),
    ("a list", lambda path: path.write_text("[]"), "is not a scorecard (not a JSON object)"),
    ("not UTF-8", lambda path: path.write_bytes(b'{"status": "\xff\xfe"}'), "is not a scorecard (not valid JSON)"),
    ("no graded_on", lambda path: edited(path, lambda card: card["setup"].pop("graded_on")),
     "is missing 'setup.graded_on'"),
    ("no summary", lambda path: edited(path, lambda card: card.pop("summary")), "is missing 'summary'"),
    ("no entry for a question",
     lambda path: edited(path, lambda card: card["summary"]["per_question"].pop("emea-march")),
     "is missing 'summary.per_question.emea-march'"),
    ("a run without expected", lambda path: edited(path, lambda card: card["runs"][0].pop("expected")),
     "is missing 'runs[0].expected'"),
    ("no schema_version", lambda path: edited(path, lambda card: card.pop("schema_version")),
     "is missing 'schema_version'"),
]


# TC-009
@pytest.mark.parametrize("damage, reason", [case[1:] for case in UNREADABLE], ids=[case[0] for case in UNREADABLE])
def test_a_file_that_is_not_a_readable_scorecard_is_refused_by_name_and_reason(tmp_path, damage, reason):
    path, _ = pair(tmp_path)
    damage(path)
    message = refusal(path, path)
    assert message == f"{path}: {reason}"
    assert "do-not-print" not in message


# TC-009 (P-7: any other read error is the "is not a scorecard" line, never a traceback)
@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file whatever its mode")
def test_a_file_that_may_not_be_read_is_refused(tmp_path):
    path, _ = pair(tmp_path)
    path.chmod(0o000)
    assert refusal(path, path) == f"{path}: is not a scorecard (cannot be read)"


# T-001's report: a summary with a total of zero would divide by zero in compare
@pytest.mark.parametrize("tally, name", [
    (lambda card: card["summary"]["overall"], "summary.overall"),
    (lambda card: card["summary"]["per_question"]["emea-march"], "summary.per_question.emea-march")])
def test_a_summary_with_a_total_of_zero_is_refused_as_having_no_runs(tmp_path, tally, name):
    path, _ = pair(tmp_path)
    edited(path, lambda card: tally(card).update(total=0, passed=0))
    assert refusal(path, path) == f"{path}: has no runs ('{name}.total' is 0)"


# TC-010
def test_an_unfinished_scorecard_is_refused_as_not_complete_not_as_missing_runs(tmp_path):
    old, _ = pair(tmp_path)
    stopped = unfinished(tmp_path / "stopped.json")
    expected = f"{stopped}: is not complete (status: incomplete); an eval that stopped early cannot be compared"
    assert refusal(stopped, old) == expected
    assert refusal(old, stopped) == expected


# TC-011
def test_another_schema_version_is_refused_before_the_status_is_looked_at(tmp_path):
    complete, _ = pair(tmp_path)
    edited(complete, lambda card: card.update(schema_version=2))
    stopped = edited(unfinished(tmp_path / "stopped.json"), lambda card: card.update(schema_version=2))
    for path in (complete, stopped):
        assert refusal(path, path) == f"{path}: schema_version 2 is not supported (this version reads 1)"


# TC-012
def test_different_question_sets_are_refused_listing_the_ids_on_one_side_only(monkeypatch, tmp_path):
    others = ["completed-orders-jan", "emea-driver", "refund-rate", "top-region"]
    for question_id in others[1:]:
        monkeypatch.setitem(EXPECTED, question_id, 1.0)
    five = write_scorecard(tmp_path / "five.json", [run(question_id, 1) for question_id in ["emea-march", *others]])
    one = write_scorecard(tmp_path / "one.json", [run("emea-march", 1)])
    two = write_scorecard(tmp_path / "two.json", [run("emea-march", 1), run("top-region", 1)])
    start = "the two scorecards cover different questions: "
    assert refusal(five, one) == start + "only in old: completed-orders-jan, emea-driver, refund-rate, top-region"
    assert refusal(one, five) == start + "only in new: completed-orders-jan, emea-driver, refund-rate, top-region"
    old, _ = pair(tmp_path)
    assert refusal(old, two) == start + "only in old: completed-orders-jan; only in new: top-region"


# TC-012 (order does not matter) and Q14 (the same file twice)
def test_the_same_questions_in_another_order_and_the_same_file_twice_are_accepted(tmp_path):
    old, new = pair(tmp_path)
    first, second = read_scorecard(old), read_scorecard(new)
    assert first["setup"]["question_ids"] == list(reversed(second["setup"]["question_ids"]))
    assert check_comparable(first, second) is None
    assert check_comparable(first, read_scorecard(old)) is None


# TC-013
def test_scorecards_graded_on_different_things_are_refused_with_both_values(tmp_path):
    old, new = pair(tmp_path)
    edited(new, with_setup("graded_on", "explanation"))
    assert refusal(old, new) == "the two scorecards were graded differently (graded_on: headline_value vs explanation)"


# TC-014
def test_a_question_with_a_different_expected_value_is_refused_with_both_values(tmp_path):
    old, new = pair(tmp_path)
    edited(new, with_expected("emea-march", 399971.0))
    assert check_comparable(read_scorecard(old), read_scorecard(new)) is None
    edited(new, with_expected("emea-march", 399972.0))
    assert refusal(old, new) == ("question 'emea-march' has a different expected value in each scorecard "
                                 "(399971.0 vs 399972.0)")


REFUSED = [
    ("not found", lambda path: path.unlink(), "bad.json: not found"),
    ("not JSON", lambda path: path.write_text("TOKEN=do-not-print\n"),
     "bad.json: is not a scorecard (not valid JSON)"),
    ("unfinished", lambda path: (path.unlink(), unfinished(path)),
     "bad.json: is not complete (status: incomplete); an eval that stopped early cannot be compared"),
    ("other version", lambda path: edited(path, lambda card: card.update(schema_version=2)),
     "bad.json: schema_version 2 is not supported (this version reads 1)"),
    ("different questions", lambda path: (path.unlink(), write_scorecard(path, [run("emea-march", 1)])),
     "the two scorecards cover different questions: only in"),
    ("different graded_on", lambda path: edited(path, with_setup("graded_on", "explanation")),
     "the two scorecards were graded differently (graded_on: "),
    ("different expected", lambda path: edited(path, with_expected("emea-march", 399972.0)),
     "question 'emea-march' has a different expected value in each scorecard ("),
]


# TC-015
@pytest.mark.parametrize("bad_is", ["old", "new"])
@pytest.mark.parametrize("damage, message", [case[1:] for case in REFUSED], ids=[case[0] for case in REFUSED])
def test_compare_command_refuses_with_one_line_exit_2_and_prints_no_comparison(
        monkeypatch, tmp_path, capsys, damage, message, bad_is):
    good, bad = pair(tmp_path)
    good.rename(tmp_path / "good.json")
    damage(bad.rename(tmp_path / "bad.json"))
    monkeypatch.chdir(tmp_path)
    before = snapshot(tmp_path)
    paths = ["bad.json", "good.json"] if bad_is == "old" else ["good.json", "bad.json"]
    monkeypatch.setattr("sys.argv", ["harness", "compare", *paths])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.startswith(f"harness: error: {message}") and printed.err.count("\n") == 1
    assert printed.err.endswith("\n") and "Traceback" not in printed.err and "do-not-print" not in printed.err
    assert snapshot(tmp_path) == before
