"""`harness compare old new`: the data it works out, the text it prints, and that it needs no config, key or git."""

import json
import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from harness import __main__ as main_module
from harness import compare as compare_module
from harness import compare_read as compare_read_module
from harness import compare_text as compare_text_module
from harness.__main__ import main
from harness.compare import CompareError, check_comparable, compare, read_scorecard
from harness.compare_text import render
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


def block(text, heading):
    """The lines of one printed block: from its heading to the next empty line."""
    lines = text.splitlines()
    (start,) = [index for index, line in enumerate(lines) if line.startswith(heading)]
    end = lines.index("", start) if "" in lines[start:] else len(lines)
    return lines[start:end]


def with_profile(**fields):
    return lambda card: card["setup"]["profile"].update(fields)


def with_code(**fields):
    return lambda card: card["setup"]["code"].update(fields)


def differs(field, old, new):
    return {"kind": "differs", "field": field, "old": old, "new": new}


# TC-016
def test_another_profile_is_shown_in_the_header_and_each_differing_field_is_a_notice(monkeypatch, tmp_path, capsys):
    old, new = pair(tmp_path)
    edited(old, with_profile(name="claude", provider="anthropic", model="claude-test", effort="high"))
    assert compared(old, new)["notices"] == [
        differs("profile.name", "claude", "gemini"), differs("profile.provider", "anthropic", "openai_compatible"),
        differs("profile.model", "claude-test", "gemini-4-hydrogen"), differs("profile.effort", "high", "")]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["harness", "compare", "old.json", "new.json"])
    assert main() == 0
    printed = capsys.readouterr()
    lines = printed.out.splitlines()
    assert printed.err == ""
    assert lines[1].startswith("  old: old.json   claude / claude-test   2 runs per question")
    assert lines[2].startswith("  new: new.json   gemini / gemini-4-hydrogen   2 runs per question")
    assert block(printed.out, "Notices") == [
        "Notices", "  profile name differs: claude → gemini", "  profile provider differs: anthropic → openai_compatible",
        "  profile model differs: claude-test → gemini-4-hydrogen", "  profile effort differs: high → (empty)"]
    assert line_of(printed.out, "emea-march").split()[:4] == ["emea-march", "1/2", "2/2", "+50.0"]


NOTICES = [
    ("max_steps", "new", lambda card: card["setup"]["limits"].update(max_steps=8),
     differs("limits.max_steps", 20, 8), "limits max_steps differs: 20 → 8"),
    ("repeat", "new", with_setup("repeat", 3), differs("repeat", 2, 3), "repeat differs: 2 → 3"),
    ("commit", "new", with_code(commit="d8fbe1e0c4a94f7fa1b2c3d4e5f60718293a4b5c"),
     differs("code.commit", "fba7756", "d8fbe1e0c4a94f7fa1b2c3d4e5f60718293a4b5c"),
     "code commit differs: fba7756 → d8fbe1e"),
    ("dirty old", "old", with_code(dirty=True), {"kind": "dirty", "side": "old"},
     "old was run with uncommitted changes (dirty)"),
    ("dirty new", "new", with_code(dirty=True), {"kind": "dirty", "side": "new"},
     "new was run with uncommitted changes (dirty)"),
    ("unknown commit", "old", with_code(commit=None, dirty=None), {"kind": "unknown_commit", "side": "old"},
     "old has no code commit recorded (version unknown)"),
]


# TC-017
@pytest.mark.parametrize("side, change, notice, line", [case[1:] for case in NOTICES], ids=[case[0] for case in NOTICES])
def test_each_other_setup_difference_gives_one_notice_and_the_table_is_still_printed(tmp_path, side, change, notice, line):
    old, new = pair(tmp_path)
    edited(old if side == "old" else new, change)
    comparison = compared(old, new)
    assert comparison["notices"] == [notice]
    assert comparison["questions"][0]["passed"] == {"old": (1, 2), "new": (2, 2), "change": 50.0}
    text = render(comparison)
    assert block(text, "Notices") == ["Notices", "  " + line]
    assert "1/2" in line_of(text, "emea-march")


# TC-017: a scorecard with no limits or code recorded is still compared; its version is unknown
def test_a_setup_without_limits_or_code_is_compared_with_the_commit_unknown(tmp_path):
    old, new = pair(tmp_path)
    edited(new, lambda card: (card["setup"].pop("limits"), card["setup"].pop("code")))
    notices = compared(old, new)["notices"]
    assert {"kind": "unknown_commit", "side": "new"} in notices and differs("limits.max_steps", 20, None) in notices
    assert all(notice.get("field") != "code.commit" for notice in notices)


# TC-018
def test_identical_setups_give_the_single_line_setups_match(tmp_path):
    old, new = pair(tmp_path)
    comparison = compared(old, new)
    assert comparison["notices"] == []
    assert block(render(comparison), "Notices") == ["Notices", "  setups match"]


STEP_BUDGET = "Step budget of 8 used up without an accepted answer."


def failing_pair(monkeypatch, folder):
    """emea-driver fails for a different reason on each side; emea-march always passes; old has two spellings."""
    monkeypatch.setitem(EXPECTED, "emea-driver", 1.0)
    old = write_scorecard(folder / "old.json", [
        run("emea-driver", 1, passed=False), run("emea-driver", 2, passed=False),
        run("emea-march", 1), run("emea-march", 2),
        run("completed-orders-jan", 1, passed=False, failure_reason="server down"),
        run("completed-orders-jan", 2, passed=False, failure_reason="Server down")])
    new = write_scorecard(folder / "new.json", [
        run("emea-driver", 1, passed=False, failure_reason=STEP_BUDGET), run("emea-driver", 2),
        run("emea-march", 1), run("emea-march", 2),
        run("completed-orders-jan", 1), run("completed-orders-jan", 2)])
    return old, new


def reason(text, old, new):
    return {"reason": text, "old": old, "new": new}


# TC-019
def test_failure_reasons_are_counted_per_side_overall_and_under_each_question_that_failed(monkeypatch, tmp_path):
    old, new = failing_pair(monkeypatch, tmp_path)
    first, second = read_scorecard(old), read_scorecard(new)
    reasons = compare(first, second)["failure_reasons"]
    assert reasons["questions"] == [
        {"question": "emea-driver", "reasons": [reason("wrong number", 2, 0), reason(STEP_BUDGET, 0, 1)]},
        {"question": "completed-orders-jan", "reasons": [reason("server down", 1, 0), reason("Server down", 1, 0)]}]
    assert reasons["overall"] == [reason("wrong number", 2, 0), reason("server down", 1, 0),
                                  reason("Server down", 1, 0), reason(STEP_BUDGET, 0, 1)]
    for side, card in (("old", first), ("new", second)):
        counted = {entry["reason"]: entry[side] for entry in reasons["overall"] if entry[side]}
        assert counted == card["summary"]["failure_reasons"]
    lines = block(render(compare(first, second)), "Failure reasons")
    assert lines[0].split() == ["Failure", "reasons", "old", "new"]
    assert [line.split() for line in lines[1:]] == [
        ["overall", "wrong", "number", "2", "0"], ["server", "down", "1", "0"], ["Server", "down", "1", "0"],
        [*STEP_BUDGET.split(), "0", "1"],
        ["emea-driver", "wrong", "number", "2", "0"], [*STEP_BUDGET.split(), "0", "1"],
        ["completed-orders-jan", "server", "down", "1", "0"], ["Server", "down", "1", "0"]]
    assert not any("emea-march" in line for line in lines)
    assert len({len(line) for line in lines}) == 1


# TC-019: no failed run on either side
def test_scorecards_with_no_failed_run_say_so_in_the_failure_reasons_block(tmp_path):
    passing = write_scorecard(tmp_path / "old.json", [run("emea-march", 1), run("emea-march", 2)])
    comparison = compared(passing, passing)
    assert comparison["failure_reasons"] == {"overall": [], "questions": []}
    assert block(render(comparison), "Failure reasons") == ["Failure reasons", "  none on either side"]


# TC-007 for the new blocks, and the order of the blocks
def test_the_blocks_come_in_a_fixed_order_and_the_new_ones_judge_nothing(monkeypatch, tmp_path):
    old, new = failing_pair(monkeypatch, tmp_path)
    edited(new, with_code(commit="d8fbe1e", dirty=True))
    edited(new, with_profile(effort="high"))
    text = render(compared(old, new))
    lines = text.splitlines()
    starts = [next(index for index, line in enumerate(lines) if line.startswith(start))
              for start in ("Comparing", "Notices", "question ", "overall ", "Failure reasons", "2 runs per question")]
    assert starts == sorted(starts) and starts[0] == 0 and starts[-1] == len(lines) - 1
    assert lines[-1] == f"2 runs per question on each side. {CAUTION}"
    assert len(block(text, "Notices")) == 4
    for word in VERDICT_WORDS:
        assert word not in text.lower()


# TC-020
def test_every_string_from_a_file_is_cleaned_and_long_reasons_are_cut_after_counting(monkeypatch, tmp_path):
    question_id, long_reason = "emea\x1b[2Jmarch", "\x1b[31m" + "x" * 495
    monkeypatch.setitem(EXPECTED, question_id, 1.0)
    rows = [run(question_id, 1, passed=False, failure_reason=long_reason),
            run(question_id, 2, passed=False, failure_reason="y" * 130 + "a"),
            run(question_id, 3, passed=False, failure_reason="y" * 130 + "b\nnext\ttab‮")]
    old = write_scorecard(tmp_path / "old.json", rows)
    new = write_scorecard(tmp_path / "new.json", rows)
    edited(new, with_profile(name="gem\x1bini", model="mo\x07del", effort="lo\x1b[0mw\r"))
    comparison = compared(old, new)
    assert [entry["reason"] for entry in comparison["failure_reasons"]["overall"]] == [row.failure_reason for row in rows]
    assert comparison["failure_reasons"]["questions"][0]["reasons"] == comparison["failure_reasons"]["overall"]
    text = render(comparison)
    assert all(character.isprintable() or character == "\n" for character in text)
    assert "gem?ini / mo?del" in text.splitlines()[2]
    assert "  profile effort differs: (empty) → lo?[0mw?" in block(text, "Notices")
    assert line_of(text, "emea?[2Jmarch").split()[1:3] == ["0/3", "0/3"]
    reasons = block(text, "Failure reasons")
    assert len(reasons) == 7 and reasons[4].startswith("  emea?[2Jmarch  ?[31m")
    assert text.count("?[31m" + "x" * 114 + "…") == 2 and "x" * 115 not in text
    assert text.count("y" * 119 + "…") == 4 and "y" * 120 not in text and "next" not in text
    for line in reasons[1:]:
        assert len(line.split()[-3]) == 120


# D4: one cleaning function; other values are cut to 60 characters
def test_clean_replaces_non_printable_characters_and_cuts_to_its_limit():
    assert compare_module.clean("a\x1b[2J\tb\nc\x00‮") == "a?[2J?b?c??"
    assert compare_module.clean("é → ü") == "é → ü"
    assert compare_module.clean(399971.0) == "399971.0" and compare_module.clean(None) == "None"
    assert compare_module.clean("z" * 60) == "z" * 60 and compare_module.clean("z" * 61) == "z" * 59 + "…"
    assert compare_module.clean("r" * 500, 120) == "r" * 119 + "…"
    assert compare_module.clean(["id"] * 40) == ("'id', " * 10).join("[]")[:59] + "…"


ESCAPED = [
    ("status", lambda path: edited(path, lambda card: card.update(status="\x1b[2Jdone")),
     "bad.json: is not complete (status: ?[2Jdone); an eval that stopped early cannot be compared"),
    ("graded_on", lambda path: edited(path, with_setup("graded_on", "\x1b[2Jother" + "g" * 80)), "(graded_on: "),
    ("schema_version", lambda path: edited(path, lambda card: card.update(schema_version="\x1b[2J2")),
     "bad.json: schema_version ?[2J2 is not supported (this version reads 1)"),
    ("expected", lambda path: edited(path, with_expected("emea-march", "\x1b[2J9")),
     "question 'emea-march' has a different expected value in each scorecard ("),
    ("a field name", lambda path: edited(path, with_setup("question_ids", ["emea-march", "orders\x1b[2J"])),
     "bad.json: is missing 'summary.per_question.orders?[2J'"),
]


def escaped_question(path):
    rows = [run("emea-march", 1), replace(run("emea-march", 1), question_id="orders\x1b[2J")]
    path.unlink()
    write_scorecard(path, rows)


# TC-021
@pytest.mark.parametrize("bad_is", ["old", "new"])
@pytest.mark.parametrize("damage, message", [*[case[1:] for case in ESCAPED], (escaped_question, "orders?[2J")],
                         ids=[*[case[0] for case in ESCAPED], "question id on one side"])
def test_a_refusal_never_prints_an_escape_character_from_a_file(monkeypatch, tmp_path, capsys, damage, message, bad_is):
    good, bad = pair(tmp_path)
    good.rename(tmp_path / "good.json")
    damage(bad.rename(tmp_path / "bad.json"))
    monkeypatch.chdir(tmp_path)
    paths = ["bad.json", "good.json"] if bad_is == "old" else ["good.json", "bad.json"]
    monkeypatch.setattr("sys.argv", ["harness", "compare", *paths])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.startswith("harness: error: ") and printed.err.count("\n") == 1
    assert message in printed.err and "?[2J" in printed.err
    assert all(character.isprintable() for character in printed.err.rstrip("\n"))
    assert len(printed.err) < 250


WRONG_TYPES = [
    ("a text total", lambda card: card["summary"]["overall"].update(total="4"),
     "'summary.overall.total' is not a number"),
    ("a true total", lambda card: card["summary"]["overall"].update(total=True),
     "'summary.overall.total' is not a number"),
    ("a list as a question id", lambda card: card["setup"]["question_ids"].__setitem__(0, ["emea-march"]),
     "'setup.question_ids[0]' is not text"),
    ("a list as a run's question id", lambda card: card["runs"][0].update(question_id=["emea-march"]),
     "'runs[0].question_id' is not text"),
    ("a text average", lambda card: card["summary"]["per_question"]["emea-march"].update(avg_steps="4.0"),
     "'summary.per_question.emea-march.avg_steps' is not a number"),
    ("a number as a failure reason", lambda card: card["runs"][1].update(failure_reason=5),
     "'runs[1].failure_reason' is not text"),
    ("a text passed", lambda card: card["runs"][0].update(passed="yes"), "'runs[0].passed' is not true or false"),
    ("a text repeat", with_setup("repeat", "2"), "'setup.repeat' is not a number"),
    ("limits as a list", with_setup("limits", []), "'setup.limits' is not an object"),
    ("a number as a commit", with_code(commit=7756), "'setup.code.commit' is not text"),
    ("failure reasons as a list", lambda card: card["summary"].update(failure_reasons=["wrong number"]),
     "'summary.failure_reasons' is not an object"),
    ("a text reason count", lambda card: card["summary"]["failure_reasons"].update({"wrong\x1bnumber": "2"}),
     "'summary.failure_reasons.wrong?number' is not a number"),
    ("no failure reasons", lambda card: card["summary"].pop("failure_reasons"),
     "is missing 'summary.failure_reasons'"),
    ("a run without passed", lambda card: card["runs"][0].pop("passed"), "is missing 'runs[0].passed'"),
]


# Carried over from T-002's gate: a hand-edited value of the wrong type is a refusal, not a traceback
@pytest.mark.parametrize("change, reason", [case[1:] for case in WRONG_TYPES], ids=[case[0] for case in WRONG_TYPES])
def test_a_value_of_the_wrong_type_is_refused_naming_the_file_and_field(monkeypatch, tmp_path, capsys, change, reason):
    old, new = pair(tmp_path)
    edited(old, change)
    assert refusal(old, new) == f"{old}: {reason}"
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(new), str(old)])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"harness: error: {old}: {reason}\n"


# TC-004 for the text module: it reads no environment and runs nothing either
def test_the_text_module_names_no_environment_config_or_process():
    source = Path(compare_text_module.__file__).read_text()
    for name in ("os", "subprocess", "environ", "load_config"):
        assert not re.search(rf"\b{name}\b", source), name


# TC-022
def test_readme_and_docstring_show_the_compare_command():
    readme = (Path(main_module.__file__).parent.parent / "README.md").read_text()
    section = readme.split("## Compare two scorecards")[1].split("\n## ")[0]
    assert "harness compare <old> <new>" in section
    assert "refuses" in section and "incomplete" in section and "different questions" in section
    assert "no key" in section and "`harness.toml`" in section
    assert "makes no claim" in section and "better" in section and "worse" in section and "chance" in section
    assert "`harness/compare.py`" in readme and "`harness/compare_text.py`" in readme
    assert "compare <old> <new>" in main_module.__doc__


# Review finding 1 (amendment A2): expected is stored unrounded, so its last bits may differ between fair pairs
def test_expected_numbers_that_differ_only_in_their_last_bits_are_the_same_value(tmp_path):
    old, new = pair(tmp_path)
    edited(old, with_expected("emea-march", 399970.56))
    edited(new, with_expected("emea-march", 399970.5600000001))
    assert check_comparable(read_scorecard(old), read_scorecard(new)) is None
    edited(new, with_expected("emea-march", 399971.56))
    assert refusal(old, new) == ("question 'emea-march' has a different expected value in each scorecard "
                                 "(399970.56 vs 399971.56)")


# A2: anything that is not a number keeps exact equality
def test_expected_values_that_are_not_numbers_must_be_equal(tmp_path):
    old, new = pair(tmp_path)
    edited(old, with_expected("emea-march", "north"))
    edited(new, with_expected("emea-march", "north"))
    assert check_comparable(read_scorecard(old), read_scorecard(new)) is None
    edited(new, with_expected("emea-march", "south"))
    assert refusal(old, new).endswith("(north vs south)")
    edited(new, with_expected("emea-march", 399971.0))
    assert refusal(old, new).endswith("(north vs 399971.0)")


def with_averages(**averages):
    def change(card):
        card["summary"]["overall"].update(averages)
        card["summary"]["per_question"]["emea-march"].update(averages)
    return change


# Review finding 2: a printed difference is the difference of the two printed values
def test_a_printed_difference_is_worked_out_from_the_two_values_as_printed(tmp_path):
    rows = [run("emea-march", 1, input_tokens=1, output_tokens=1)]
    old = edited(write_scorecard(tmp_path / "old.json", rows), with_averages(avg_steps=1.05, avg_input_tokens=8654.5))
    new = edited(write_scorecard(tmp_path / "new.json", rows), with_averages(avg_steps=1.15, avg_input_tokens=8655.5))
    comparison = compared(old, new)
    for label in ("emea-march", "overall"):
        cells = line_of(render(comparison), label).split()
        assert cells[5:8] == ["1.1", "1.1", "0.0"]
        assert cells[8:11] == ["8,654", "8,656", "+2"]
    # The data keeps the difference of the stored averages.
    assert comparison["overall"]["steps"]["diff"] == 0.1 and comparison["overall"]["input_tokens"]["diff"] == 1.0


# Review finding 3 (amendment A3): a token average covers only the runs that reported usage
def test_a_token_average_over_fewer_runs_than_the_side_has_shows_how_many(tmp_path):
    usage = {"input_tokens": 100, "output_tokens": 10}
    orders = [run("completed-orders-jan", repeat, **usage) for repeat in (1, 2, 3)]
    old = write_scorecard(tmp_path / "old.json", [
        run("emea-march", 1, **usage), run("emea-march", 2), run("emea-march", 3), *orders])
    new = write_scorecard(tmp_path / "new.json", [
        *[run("emea-march", repeat, **usage) for repeat in (1, 2, 3)], *orders])
    comparison = compared(old, new)
    march, jan = comparison["questions"]
    assert march["usage_runs"] == {"old": {"input_tokens": 1, "output_tokens": 1},
                                   "new": {"input_tokens": 3, "output_tokens": 3}}
    assert jan["usage_runs"]["old"] == jan["usage_runs"]["new"] == {"input_tokens": 3, "output_tokens": 3}
    assert comparison["overall"]["usage_runs"] == {"old": {"input_tokens": 4, "output_tokens": 4},
                                                   "new": {"input_tokens": 6, "output_tokens": 6}}
    text = render(comparison)
    assert re.split(r"\s{2,}", line_of(text, "emea-march"))[7:13] == ["100 (1/3)", "100", "0", "10 (1/3)", "10", "0"]
    assert re.split(r"\s{2,}", line_of(text, "overall"))[7:13] == ["100 (4/6)", "100", "0", "10 (4/6)", "10", "0"]
    assert "(" not in line_of(text, "completed-orders-jan")
    assert len({len(line) for line in block(text, "question")}) == 1


def literally(text):
    """Put text where the sentinel -12345 was written: a number json.dumps would not write that way."""
    def damage(path):
        edited(path, lambda card: card["summary"]["overall"].update(avg_steps=-12345))
        path.write_text(path.read_text().replace("-12345", text))
    return damage


def overall(**fields):
    return lambda path: edited(path, lambda card: card["summary"]["overall"].update(fields))


NOT_FINITE = "is not a scorecard (a number is not finite or too large, or the nesting is too deep)"
NO_SENSE = "'summary.overall' needs whole numbers with 0 <= passed <= total"
HOSTILE = [
    ("a 5000-digit integer", literally("9" * 5000), NOT_FINITE),
    ("deep nesting", lambda path: path.write_text("[" * 100000), NOT_FINITE),
    ("an average of 10**400", overall(avg_steps=10 ** 400), NOT_FINITE),
    ("passed of 10**400", overall(passed=10 ** 400), NOT_FINITE),
    ("an average of 1e400", literally("1e400"), NOT_FINITE),
    ("a NaN average", overall(avg_seconds=float("nan")), NOT_FINITE),
    ("an Infinity total", overall(total=float("inf")), NOT_FINITE),
    ("a -Infinity average", overall(avg_steps=float("-inf")), NOT_FINITE),
    ("a NaN expected", lambda path: edited(path, with_expected("emea-march", float("nan"))), NOT_FINITE),
    ("a negative total", overall(passed=5, total=-2), NO_SENSE),
    ("more passed than total", overall(passed=5, total=4), NO_SENSE),
    ("negative passed", overall(passed=-1), NO_SENSE),
    ("a total that is not whole", overall(total=4.5), NO_SENSE),
    ("a negative average", overall(avg_input_tokens=-1), "'summary.overall.avg_input_tokens' is below 0"),
]


# Review finding 4: a hostile or nonsensical file is one refusal line, never a traceback or a meaningless figure
@pytest.mark.parametrize("damage, reason", [case[1:] for case in HOSTILE], ids=[case[0] for case in HOSTILE])
def test_a_hostile_or_nonsensical_file_is_refused_with_one_line(monkeypatch, tmp_path, capsys, damage, reason):
    old, new = pair(tmp_path)
    damage(old)
    assert refusal(old, old) == f"{old}: {reason}"
    monkeypatch.setattr("sys.argv", ["harness", "compare", str(new), str(old)])
    assert main() == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"harness: error: {old}: {reason}\n"


# Review finding 5: with different repeats the counts are of different numbers of runs
def test_failure_reason_headings_state_each_sides_runs_when_the_repeats_differ(tmp_path):
    old = write_scorecard(tmp_path / "old.json", [run("emea-march", repeat, passed=False) for repeat in (1, 2)])
    new = write_scorecard(tmp_path / "new.json", [run("emea-march", repeat, passed=False) for repeat in (1, 2, 3, 4)])
    lines = block(render(compared(old, new)), "Failure reasons")
    assert re.split(r"\s{2,}", lines[0]) == ["Failure reasons", "old (of 2 per question)", "new (of 4 per question)"]
    assert lines[1].split() == ["overall", "wrong", "number", "2", "4"]
    assert len({len(line) for line in lines}) == 1
    same = block(render(compared(old, old)), "Failure reasons")
    assert same[0].split() == ["Failure", "reasons", "old", "new"]


# Review finding 6
def test_a_listed_question_with_no_runs_is_refused_naming_the_file_and_the_question(tmp_path):
    old, new = pair(tmp_path)
    edited(new, lambda card: card.update(runs=[row for row in card["runs"] if row["question_id"] != "emea-march"]))
    assert refusal(old, new) == f"{new}: question 'emea-march' has no runs"
    assert refusal(new, old) == f"{new}: question 'emea-march' has no runs"


# Review finding 6
def test_question_ids_that_repeat_an_id_are_refused_naming_the_file(tmp_path):
    old, new = pair(tmp_path)
    edited(old, lambda card: card["setup"]["question_ids"].append("emea-march"))
    assert refusal(old, new) == f"{old}: 'setup.question_ids' lists a question more than once"
    assert refusal(old, old) == f"{old}: 'setup.question_ids' lists a question more than once"


# Review finding 7
def test_each_module_docstring_says_what_the_module_does_now():
    assert "render" not in compare_module.__doc__.split("\n")[0]
    # After amendment A4 reading lives in harness.compare_read; this module checks the pair and compares.
    assert "check the pair" in compare_module.__doc__ and "compare_read" in compare_module.__doc__
    assert "Read one scorecard file" in compare_read_module.__doc__
    assert "A1" in compare_text_module.__doc__ and "D6" in compare_text_module.__doc__


# The explanation check (.sdlc/explanation-check/test-plan.md, TC-023 to TC-025).
ANSWER_CHECKS = ["headline_value", "answer_text"]
CHECKS_NOTICE = "  answer_checks differs: headline_value → headline_value, answer_text"


def before_the_text_check(path):
    """A scorecard as written before the feature: no answer_checks, no text_rejections on a row."""
    def change(card):
        card["setup"].pop("answer_checks", None)
        for row in card["runs"]:
            row.pop("text_rejections", None)
    return edited(path, change)


def checks_notices(old, new):
    return [notice for notice in compared(old, new)["notices"] if notice.get("field") == "answer_checks"]


# TC-023
def test_an_old_scorecard_compares_with_a_new_one_under_an_answer_checks_notice(monkeypatch, tmp_path, capsys):
    old, new = pair(tmp_path)
    before_the_text_check(old)
    edited(new, with_setup("answer_checks", ANSWER_CHECKS))
    assert "answer_checks" not in json.loads(old.read_text())["setup"]
    assert all("text_rejections" not in row for row in json.loads(old.read_text())["runs"])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["harness", "compare", "old.json", "new.json"])
    assert main() == 0
    printed = capsys.readouterr()
    assert printed.err == "" and block(printed.out, "Notices") == ["Notices", CHECKS_NOTICE]
    assert line_of(printed.out, "emea-march").split()[:4] == ["emea-march", "1/2", "2/2", "+50.0"]
    assert line_of(printed.out, "overall").split()[:3] == ["overall", "3/4", "3/4"]


# TC-023: the notice as data, either way round
def test_the_answer_checks_notice_holds_each_side_as_comma_joined_text(tmp_path):
    old, new = pair(tmp_path)
    edited(new, with_setup("answer_checks", ANSWER_CHECKS))
    assert compared(old, new)["notices"] == [differs("answer_checks", "headline_value", "headline_value, answer_text")]
    assert compared(new, old)["notices"] == [differs("answer_checks", "headline_value, answer_text", "headline_value")]


# TC-024
@pytest.mark.parametrize("checks", [ANSWER_CHECKS, None], ids=["both with", "both without"])
def test_scorecards_with_the_same_answer_checks_give_no_such_notice(tmp_path, checks):
    old, new = pair(tmp_path)
    for path in (old, new):
        before_the_text_check(path)
        if checks:
            edited(path, with_setup("answer_checks", checks))
    comparison = compared(old, new)
    assert comparison["notices"] == []
    assert block(render(comparison), "Notices") == ["Notices", "  setups match"]


# TC-025
def test_new_scorecards_graded_on_different_things_are_still_refused(tmp_path):
    old, new = pair(tmp_path)
    for path in (old, new):
        edited(path, with_setup("answer_checks", ANSWER_CHECKS))
    edited(new, with_setup("graded_on", "explanation"))
    assert refusal(old, new) == "the two scorecards were graded differently (graded_on: headline_value vs explanation)"


# TC-025, SC-001
@pytest.mark.parametrize("value, shown", [
    ("everything", "everything"), (7, "7"), (["headline_value", "\x1b[2Jwiped"], "headline_value, ?[2Jwiped"),
    ([], "(empty)"), ([1, None], "1, None"), ({"a": 1}, "{'a': 1}"), (None, "None")],
    ids=["a string", "a number", "an escape in a list", "an empty list", "a list of other things", "an object", "null"])
def test_a_hand_edited_answer_checks_is_a_notice_with_cleaned_text_never_a_refusal(monkeypatch, tmp_path, capsys, value, shown):
    old, new = pair(tmp_path)
    edited(new, with_setup("answer_checks", value))
    check_comparable(read_scorecard(old), read_scorecard(new))
    assert len(checks_notices(old, new)) == 1
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["harness", "compare", "old.json", "new.json"])
    assert main() == 0
    printed = capsys.readouterr()
    assert printed.err == "" and "\x1b" not in printed.out
    assert block(printed.out, "Notices") == ["Notices", f"  answer_checks differs: headline_value → {shown}"]
    assert "1/2" in line_of(printed.out, "emea-march")


# metric-layer TC-007 (D-8): scorecards answered from different data are never compared.
def with_data(path, **setup):
    card = read_scorecard(path)
    card["setup"].update(setup)
    return card


def test_scorecards_from_the_warehouse_and_the_curated_files_are_refused(tmp_path):
    old, new = pair(tmp_path)
    dates = {"emea-march": "2026-05-14", "completed-orders-jan": "2026-05-14"}
    curated = with_data(new, data_source="curated", as_of=dates)
    with pytest.raises(CompareError) as refused:
        check_comparable(read_scorecard(old), curated)
    assert str(refused.value) == "the two scorecards read different data (data_source: warehouse vs curated)"
    with pytest.raises(CompareError, match=r"\(data_source: curated vs warehouse\)"):
        check_comparable(curated, with_data(old, data_source="warehouse"))


def test_a_question_answered_as_of_another_date_is_refused(tmp_path):
    old, new = pair(tmp_path)
    may = {"emea-march": "2026-05-14", "completed-orders-jan": "2026-05-14"}
    april = {**may, "completed-orders-jan": "2026-04-30"}
    with pytest.raises(CompareError) as refused:
        check_comparable(with_data(old, data_source="curated", as_of=may),
                         with_data(new, data_source="curated", as_of=april))
    assert str(refused.value) == ("question 'completed-orders-jan' was answered as of a different date in each "
                                  "scorecard (2026-05-14 vs 2026-04-30)")
    with pytest.raises(CompareError, match=r"\(none vs 2026-05-14\)"):
        check_comparable(with_data(old, data_source="curated", as_of={}),
                         with_data(new, data_source="curated", as_of=may))


def test_scorecards_on_the_same_data_and_dates_are_accepted(tmp_path):
    old, new = pair(tmp_path)
    may = {"emea-march": "2026-05-14", "completed-orders-jan": "2026-05-14"}
    assert check_comparable(with_data(old, data_source="curated", as_of=may),
                            with_data(new, data_source="curated", as_of=dict(may))) is None
    assert check_comparable(read_scorecard(old), with_data(new, data_source="warehouse")) is None


def test_a_scorecard_whose_as_of_is_not_an_object_is_refused_on_reading(tmp_path):
    old, _ = pair(tmp_path)
    card = json.loads(old.read_text())
    card["setup"]["as_of"] = "2026-05-14"
    old.write_text(json.dumps(card))
    with pytest.raises(CompareError, match="setup.as_of"):
        read_scorecard(old)
