"""The saved file is read only through shape checks, and never written in a form its reader refuses (monitor T-003).

TC-221, TC-222, TC-SEC-203, TC-SEC-204, TC-SEC-205 (SA-3, SA-4, D-10, P-14). The shape tests use hand-built
files: their numbers are arbitrary, as the reader judges form, not arithmetic. The command's own file comes
from the real lake, so its numbers are the metric layer's.
"""

import dataclasses
import json
import math
import os
import threading
from datetime import date

import pytest

from harness import monitor_file, monitor_settings, tools
from harness.monitor_file import NO_FILE, READ, UNREADABLE, read, save, saved_path
from harness.monitor_shape import REASON_CATEGORIES, REASONS, SETTING_RANGES, Expected, Month, Row, Saved, Why, \
    as_record
from tests.dashboard_support import METRICS, run_command
from tests.monitor_support import APRIL_15, DEFAULTS, april_15_lake, monitor_project  # noqa: F401

MARCH = Month("2026-03-01", "2026-03-31", "March 2026")
FEBRUARY = Month("2026-02-01", "2026-02-28", "February 2026")
EXPECTED = Expected(as_of=APRIL_15, period=MARCH, previous=FEBRUARY, metrics=METRICS)
# Planted in hostile files: no reason may ever hold it.
MARKER = "PLANTED-7f3a"


def row(metric="net_revenue", slice_name="", value_of_slice="", why=None, **numbers) -> Row:
    values = {"value": 90.0, "previous_value": 100.0, "change": -10.0, "percent_change": -10.0, "share": 1.0,
              "weight": 10.0, **numbers}
    return Row(metric=metric, unit=METRICS[metric].unit, slice=slice_name, value_of_slice=value_of_slice,
               why=why or Why(), **values)


def saved(rows=None, **fields) -> Saved:
    values = {"as_of": "2026-04-15", "ran_at": "2026-12-19T10:15:00", "period": MARCH, "previous": FEBRUARY,
              "lake": {"name": "as_of=2026-04-15.duckdb", "size": 1234567, "modified_ns": 1766139300123456789},
              "settings": dict(DEFAULTS), "agent": "pydantic_agent", "candidates": 131, "new_values_left_out": 0,
              "rows": tuple(rows if rows is not None else [row(), row(slice_name="country", value_of_slice="DE")]),
              **fields}
    return Saved(**values)


def record() -> dict:
    return json.loads(json.dumps(as_record(saved())))


def plant(root, text) -> None:
    path = saved_path(root, APRIL_15)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))


def plant_record(root, value) -> None:
    plant(root, json.dumps(value))


def assert_unreadable(reading) -> None:
    assert reading.state == UNREADABLE and reading.saved is None
    assert reading.reason in REASONS and MARKER not in reading.reason


# --- TC-221: the longest file the design allows is written, read back whole and stays under the cap ---

def test_tc221_fifty_rows_of_longest_non_ascii_text_round_trip_under_256_kb(tmp_path):
    # Every character outside ASCII, so each is written as a six-byte \uXXXX escape: the largest form.
    long_text = ("中文€ü" * 500)[:2000]
    caveats = tuple(("注意—Ü" * 75)[:300] for _ in range(5))
    rows = [row(why=Why(state="explained", text=long_text, trace=f"runs/2026-12-19T10-15-0{number}.jsonl",
                        caveats=caveats)) for number in range(10)]
    rows += [row(slice_name="country", value_of_slice=f"C{number}") for number in range(40)]
    written = saved(rows=rows, model={"name": "claude", "model": "claude-opus-5-5"})
    path = save(tmp_path, written, EXPECTED)
    assert path.stat().st_size < 256 * 1024
    reading = read(tmp_path, EXPECTED)
    assert (reading.state, reading.reason) == (READ, "")
    assert reading.saved == written


def test_tc221_negative_zero_and_a_vanished_row_are_read_as_written(tmp_path):
    written = saved(rows=[row(change=-0.0, weight=0.0),
                          row(slice_name="country", value_of_slice="DE", value=None, change=-100.0,
                              percent_change=-100.0, share=0.5, weight=50.0)])
    save(tmp_path, written, EXPECTED)
    assert read(tmp_path, EXPECTED).saved == written


# --- TC-222: no file is its own answer; damaged files are unreadable with a fixed reason ---

def test_tc222_no_file_is_not_unreadable(tmp_path):
    reading = read(tmp_path, EXPECTED)
    assert (reading.state, reading.reason, reading.saved) == (NO_FILE, "", None)
    (tmp_path / "monitor").mkdir()
    assert read(tmp_path, EXPECTED).state == NO_FILE


def test_tc222_reasons_are_fixed_words_and_categories_match_the_agent():
    assert all(isinstance(reason, str) and reason.isascii() for reason in REASONS)
    assert REASON_CATEGORIES == tools.REASON_CATEGORIES
    # The reader keeps its own copy of the ranges (its module may not import monitor_settings); they must agree.
    assert SETTING_RANGES == monitor_settings.RANGES


def _set(path, value):
    def change(content):
        target = content
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        return content
    return change


def _drop(path):
    def change(content):
        target = content
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
        return content
    return change


ROW = ("rows", 0)
WHY = ("rows", 0, "why")
DAMAGED_RECORDS = {
    "schema 0": _set(("schema_version",), 0),
    "schema 2": _set(("schema_version",), 2),
    "schema text": _set(("schema_version",), "1"),
    "schema bool": _set(("schema_version",), True),
    "another as_of": _set(("as_of",), "2026-04-14"),
    "another period": _set(("period", "start"), "2026-02-01"),
    "another previous label": _set(("previous", "label"), "Feb"),
    "unknown metric": _set((*ROW, "metric"), "net_revenue_x"),
    "slice not allowed": _set((*ROW, "slice"), "category"),
    "slice on a ratio": lambda content: _set((*ROW, "unit"), "percent")(
        _set((*ROW, "metric"), "refund_rate")(_set((*ROW, "slice"), "country")(content))),
    "unit not the metric's": _set((*ROW, "unit"), "percent"),
    "value of slice without a slice": _set((*ROW, "value_of_slice"), "DE"),
    "slice without a value": _set(("rows", 1, "value_of_slice"), ""),
    "value of slice too long": _set(("rows", 1, "value_of_slice"), "D" * 81),
    "value of slice a number": _set(("rows", 1, "value_of_slice"), 7),
    "value 1e16": _set((*ROW, "value"), 1e16),
    "value true": _set((*ROW, "value"), True),
    "value text": _set((*ROW, "value"), "90"),
    "value missing not at -100": _set((*ROW, "value"), None),
    "previous value missing": _set((*ROW, "previous_value"), None),
    "weight a list": _set((*ROW, "weight"), [1]),
    "unknown state": _set((*WHY, "state"), "guessed"),
    "unknown category": _set((*WHY, "reason_category"), "because"),
    "trace absolute": _set((*WHY, "trace"), "/Users/someone/runs/x.jsonl"),
    "trace with ..": _set((*WHY, "trace"), "runs/../x.jsonl"),
    "trace in a folder": _set((*WHY, "trace"), "runs/a/x.jsonl"),
    "trace not runs": _set((*WHY, "trace"), "x.jsonl"),
    "text with an escape sequence": _set((*WHY, "text"), f"\x1b[31m{MARKER}"),
    "text with a direction override": _set((*WHY, "text"), f"‮{MARKER}"),
    "text over its cap": _set((*WHY, "text"), "a" * 2001),
    "text not text": _set((*WHY, "text"), {"a": MARKER}),
    "six caveats": _set((*WHY, "caveats"), ["c"] * 6),
    "caveat over its cap": _set((*WHY, "caveats"), ["c" * 301]),
    "caveat not text": _set((*WHY, "caveats"), [1]),
    "caveats not a list": _set((*WHY, "caveats"), "c"),
    "51 rows": lambda content: {**content, "rows": [content["rows"][0]] * 51},
    "rows not a list": _set(("rows",), {}),
    "row not an object": _set(("rows",), [MARKER]),
    "missing top field": _drop(("candidates",)),
    "missing row field": _drop((*ROW, "share")),
    "missing why field": _drop((*WHY, "trace")),
    "extra top field": _set(("extra",), MARKER),
    "extra row field": _set((*ROW, "extra"), 1),
    "unknown agent": _set(("agent",), "other_agent"),
    "agent not text": _set(("agent",), None),
    "model name with a space": _set(("model",), {"name": "a b", "model": "m"}),
    "model over 80": _set(("model",), {"name": "a", "model": "m" * 81}),
    "model with an extra key": _set(("model",), {"name": "a", "model": "m", "key": MARKER}),
    "ran_at not to the second": _set(("ran_at",), "2026-12-19T10:15"),
    "ran_at not a time": _set(("ran_at",), "2026-13-45T99:99:99"),
    "ran_at with other digits": _set(("ran_at",), "２０２６-12-19T10:15:00"),
    "max_rows out of range": _set(("settings", "max_rows"), 51),
    "explain_rows a bool": _set(("settings", "explain_rows"), True),
    "threshold a string": _set(("settings", "threshold_percent"), "10"),
    "rows_per_metric a float": _set(("settings", "rows_per_metric"), 3.0),
    "settings missing a key": _drop(("settings", "explain_rows")),
    "lake size a bool": _set(("lake", "size"), True),
    "lake name a path": _set(("lake", "name"), "../as_of=2026-04-15.duckdb"),
    "lake name with a control": _set(("lake", "name"), "a\x07b"),
    "lake missing a key": _drop(("lake", "modified_ns")),
    "candidates negative": _set(("candidates",), -1),
    "candidates a float": _set(("candidates",), 131.0),
    "new values a bool": _set(("new_values_left_out",), False),
    "period not an object": _set(("period",), "March"),
}


@pytest.mark.parametrize("damage", DAMAGED_RECORDS.values(), ids=DAMAGED_RECORDS.keys())
def test_tc_sec203_each_damaged_record_is_unreadable_with_a_fixed_reason(tmp_path, damage):
    plant_record(tmp_path, damage(record()))
    assert_unreadable(read(tmp_path, EXPECTED))


def _valid_text() -> str:
    return json.dumps(record())


DAMAGED_TEXTS = {
    "NaN": lambda: _valid_text().replace('"value": 90.0', '"value": NaN', 1),
    "Infinity": lambda: _valid_text().replace('"value": 90.0', '"value": Infinity', 1),
    "-Infinity": lambda: _valid_text().replace('"value": 90.0', '"value": -Infinity', 1),
    "a 400-digit integer": lambda: _valid_text().replace('"value": 90.0', '"value": ' + "9" * 400, 1),
    "a 5000-digit integer": lambda: _valid_text().replace('"value": 90.0', '"value": ' + "9" * 5000, 1),
    "1e400": lambda: _valid_text().replace('"value": 90.0', '"value": 1e400', 1),
    "a duplicate key": lambda: _valid_text().replace('"agent": "pydantic_agent"',
                                                     '"agent": "pydantic_agent", "agent": "harness"', 1),
    "not JSON": lambda: f"{MARKER} is not json",
    "empty": lambda: "",
    "a list": lambda: json.dumps([record()]),
    "a number": lambda: "1",
    "deep nesting": lambda: "[" * 200_000 + "]" * 200_000,
    "deep nesting in a field": lambda: _valid_text().replace('"agent": "pydantic_agent"',
                                                             '"agent": ' + "[" * 5000 + "]" * 5000, 1),
    "not UTF-8": lambda: b'{"schema_version": 1, "as_of": "\xff\xfe"}',
    "a lone surrogate": lambda: _valid_text().replace('"text": ""', '"text": "\\ud800"', 1),
}


@pytest.mark.parametrize("make", DAMAGED_TEXTS.values(), ids=DAMAGED_TEXTS.keys())
def test_tc_sec203_damaged_text_is_unreadable_and_reading_never_raises(tmp_path, make):
    plant(tmp_path, make())
    assert_unreadable(read(tmp_path, EXPECTED))


def test_tc_sec203_a_file_for_another_date_or_other_periods_is_unreadable(tmp_path):
    save(tmp_path, saved(), EXPECTED)
    assert read(tmp_path, EXPECTED).state == READ
    for other in (dataclasses.replace(EXPECTED, period=FEBRUARY),
                  dataclasses.replace(EXPECTED, previous=MARCH),
                  dataclasses.replace(EXPECTED, metrics={})):
        assert_unreadable(read(tmp_path, other))


# --- TC-SEC-204: only a regular file, not a link, in a real folder, through a bounded read ---

def test_tc_sec204_a_link_to_a_valid_file_is_unreadable(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    save(elsewhere, saved(), EXPECTED)
    (tmp_path / "monitor").mkdir()
    saved_path(tmp_path, APRIL_15).symlink_to(saved_path(elsewhere, APRIL_15))
    assert_unreadable(read(tmp_path, EXPECTED))


def test_tc_sec204_a_broken_link_is_unreadable_not_no_file(tmp_path):
    (tmp_path / "monitor").mkdir()
    saved_path(tmp_path, APRIL_15).symlink_to(tmp_path / "nowhere.json")
    assert_unreadable(read(tmp_path, EXPECTED))


def test_tc_sec204_a_folder_at_the_path_is_unreadable(tmp_path):
    saved_path(tmp_path, APRIL_15).mkdir(parents=True)
    assert_unreadable(read(tmp_path, EXPECTED))


def test_tc_sec204_a_named_pipe_returns_at_once(tmp_path):
    (tmp_path / "monitor").mkdir()
    os.mkfifo(saved_path(tmp_path, APRIL_15))
    readings = []
    worker = threading.Thread(target=lambda: readings.append(read(tmp_path, EXPECTED)), daemon=True)
    worker.start()
    worker.join(timeout=5)
    assert not worker.is_alive(), "reading a named pipe hung"
    assert_unreadable(readings[0])


def test_tc_sec204_a_monitor_folder_that_is_a_link_is_unreadable(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    save(elsewhere, saved(), EXPECTED)
    (tmp_path / "monitor").symlink_to(elsewhere / "monitor", target_is_directory=True)
    assert_unreadable(read(tmp_path, EXPECTED))


def test_tc_sec204_a_file_one_byte_over_the_cap_is_unreadable_and_nothing_beyond_is_read(tmp_path, monkeypatch):
    text = _valid_text()
    plant(tmp_path, text + " " * (256 * 1024 + 1 - len(text)))
    assert_unreadable(read(tmp_path, EXPECTED))
    plant(tmp_path, text + " " * (256 * 1024 - len(text)))
    assert read(tmp_path, EXPECTED).state == READ

    plant(tmp_path, text + " " * (8 * 1024 * 1024))
    asked = []
    real_read = os.read

    def counting(handle, size):
        asked.append(size)
        return real_read(handle, size)
    monkeypatch.setattr(monitor_file.os, "read", counting)
    assert_unreadable(read(tmp_path, EXPECTED))
    assert 0 < sum(asked) <= 256 * 1024 + 1


def test_tc_sec204_the_reader_imports_nothing_of_the_agent():
    import ast
    from pathlib import Path

    for name in ("monitor_shape.py", "monitor_file.py"):
        tree = ast.parse((Path(monitor_file.__file__).parent / name).read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        assert not {module for module in imported if module and module.split(".")[0] == "harness"
                    and module.split(".")[1] in ("app", "loop", "tools", "models", "compare_read")}, name


# --- TC-SEC-205: the command never moves into place a file its reader refuses ---

@pytest.fixture
def april_project(tmp_path, april_15_lake, monkeypatch):  # noqa: F811
    folder = (tmp_path / "project").resolve()
    config_file = monitor_project(folder, april_15_lake.parent.parent)
    monkeypatch.chdir(folder)
    return config_file


def _run(monkeypatch, config_file) -> int:
    return run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15")


def test_tc_sec205_the_commands_own_file_reads_back_with_its_rows(april_project, monkeypatch, capsys):
    assert _run(monkeypatch, april_project) == 0
    capsys.readouterr()
    content = json.loads(saved_path(april_project.parent, APRIL_15).read_text(encoding="utf-8"))
    expected = Expected(as_of=APRIL_15, period=Month(**content["period"]), previous=Month(**content["previous"]),
                        metrics=METRICS)
    reading = read(april_project.parent, expected)
    assert reading.state == READ
    assert json.loads(json.dumps(as_record(reading.saved))) == content


def _earlier_file(monkeypatch, config_file, capsys) -> bytes:
    assert _run(monkeypatch, config_file) == 0
    capsys.readouterr()
    return saved_path(config_file.parent, APRIL_15).read_bytes()


def _assert_nothing_changed(config_file, earlier: bytes, capsys) -> None:
    captured = capsys.readouterr()
    assert captured.err.count("\n") == 1 and "Traceback" not in captured.err
    folder = config_file.parent / "monitor"
    assert [path.name for path in folder.iterdir()] == ["as_of=2026-04-15.json"]
    assert saved_path(config_file.parent, APRIL_15).read_bytes() == earlier


def test_tc_sec205_a_non_finite_value_is_exit_1_and_the_earlier_file_is_kept(april_project, monkeypatch, capsys):
    earlier = _earlier_file(monkeypatch, april_project, capsys)
    from harness import monitor

    real_find = monitor.find_rows

    def poisoned(*arguments):
        found = real_find(*arguments)
        found.rows[0] = dataclasses.replace(found.rows[0], value=math.nan)
        return found
    monkeypatch.setattr(monitor, "find_rows", poisoned)
    assert _run(monkeypatch, april_project) == 1
    _assert_nothing_changed(april_project, earlier, capsys)


def test_tc_sec205_a_refusing_reader_is_exit_1_no_temporary_file_and_the_earlier_file_kept(april_project,
                                                                                         monkeypatch, capsys):
    earlier = _earlier_file(monkeypatch, april_project, capsys)
    monkeypatch.setattr(monitor_file, "check", lambda content, expected: "too many rows")
    assert _run(monkeypatch, april_project) == 1
    _assert_nothing_changed(april_project, earlier, capsys)


def test_tc_sec205_the_read_back_reads_what_was_written_not_what_was_meant(tmp_path, monkeypatch):
    # The text on disk is what the reader sees: a write that comes out wrong is caught before the move.
    real_fdopen = os.fdopen

    class Truncating:
        def __init__(self, handle, mode):
            self.file = real_fdopen(handle, mode)

        def __enter__(self):
            return self

        def __exit__(self, *details):
            self.file.close()

        def write(self, data):
            return self.file.write(data[: len(data) // 2])
    monkeypatch.setattr(monitor_file.os, "fdopen", Truncating)
    with pytest.raises(monitor_file.MonitorFileError):
        save(tmp_path, saved(), EXPECTED)
    assert list((tmp_path / "monitor").iterdir()) == []


def test_tc_sec205_save_refuses_a_saved_whose_date_is_not_the_expected_one(tmp_path):
    with pytest.raises(monitor_file.MonitorFileError):
        save(tmp_path, saved(as_of="2026-04-14"), EXPECTED)
    assert list((tmp_path / "monitor").iterdir()) == []
    assert not saved_path(tmp_path, date(2026, 4, 14)).exists()
