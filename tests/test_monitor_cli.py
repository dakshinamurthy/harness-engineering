"""`monitor --no-explain` saves the rows with no model, key or network (monitor T-001).

E2E-201 to E2E-203, TC-206 to TC-208, TC-210, TC-SEC-201. Each test runs the real command line in process
inside a project folder under tmp_path.
"""

import json
import os
import socket
import stat
from datetime import datetime

import duckdb
import pytest

from harness.sql_runner import QueryRejected
from tests.dashboard_support import MAY_14, REPO, UNSET_KEY, lake_root, run_command, run_harness
from tests.monitor_support import APRIL_15, DEFAULTS, MONTHS, april_15_lake, monitor_project  # noqa: F401

ROW_FIELDS = {"metric", "unit", "slice", "value_of_slice", "value", "previous_value", "change", "percent_change",
              "share", "weight", "why"}


def refusing(called: list, name: str):
    def refuse(*arguments, **named):
        called.append(name)
        raise AssertionError(f"{name} was called by monitor --no-explain")
    return refuse


@pytest.fixture
def refused(monkeypatch):
    """load_config, open_session, open_model and sockets all refuse; returns the list of what was called."""
    called = []
    monkeypatch.setattr("harness.__main__.load_config", refusing(called, "load_config"))
    monkeypatch.setattr("harness.config.load_config", refusing(called, "load_config"))
    # harness.monitor_why loads a profile only to explain rows (P-1); without raising=False a renamed import fails here.
    monkeypatch.setattr("harness.monitor_why.load_config", refusing(called, "load_config"))
    monkeypatch.setattr("harness.app.open_session", refusing(called, "open_session"))
    monkeypatch.setattr("pydantic_agent.app.open_model", refusing(called, "open_model"))
    monkeypatch.setattr(socket, "socket", refusing(called, "socket.socket"))
    monkeypatch.delenv(UNSET_KEY, raising=False)
    return called


@pytest.fixture
def april_project(tmp_path, april_15_lake, monkeypatch):  # noqa: F811
    folder = (tmp_path / "project").resolve()
    config_file = monitor_project(folder, april_15_lake.parent.parent)
    monkeypatch.chdir(folder)
    return config_file


def files_under(folder) -> set:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*")}


def saved_file(config_file, as_of):
    return config_file.parent / "monitor" / f"as_of={as_of.isoformat()}.json"


# E2E-201 (R-001, R-003, R-007, D-13, UF-201)
def test_e2e201_no_explain_saves_ten_rows_with_no_model_key_or_network(april_project, refused, monkeypatch, capsys):
    before = files_under(april_project.parent)
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    printed = capsys.readouterr()
    assert refused == [] and printed.err == ""
    path = saved_file(april_project, APRIL_15)
    assert files_under(april_project.parent) - before == {"monitor", "monitor/as_of=2026-04-15.json"}
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["rows"]) == 10
    assert max(sum(row["metric"] == name for row in saved["rows"]) for name in {r["metric"] for r in saved["rows"]}) <= 3
    assert {row["why"]["state"] for row in saved["rows"]} == {"not_explained"}
    lines = printed.out.splitlines()
    assert len(lines) == 11 and lines[-1] == str(path)
    for number, (line, row) in enumerate(zip(lines, saved["rows"]), start=1):
        assert line.startswith(f"{number}. {row['metric']} · ")
        where = f"{row['slice']} = {row['value_of_slice']}" if row["slice"] else "whole metric"
        assert f" · {where} · " in line and line.endswith(" · not explained")


# E2E-202 (R-001, UF-204)
def test_e2e202_without_a_date_the_newest_file_is_used_from_both_command_lines(tmp_path, curated_lake, refused,
                                                                              monkeypatch, capsys):
    first = monitor_project(tmp_path / "first", lake_root(curated_lake))
    second = monitor_project(tmp_path / "second", lake_root(curated_lake))
    assert run_harness(monkeypatch, "--config", first, "monitor", "--no-explain") == 0
    assert run_command(monkeypatch, "--config", second, "monitor", "--no-explain") == 0
    assert refused == [] and capsys.readouterr().err == ""
    records = [json.loads(saved_file(config, MAY_14).read_text(encoding="utf-8")) for config in (first, second)]
    assert [record["agent"] for record in records] == ["harness", "pydantic_agent"]
    for record in records:
        record.pop("agent"), record.pop("ran_at")
    assert records[0] == records[1]
    assert [path.name for path in (tmp_path / "first" / "monitor").iterdir()] == ["as_of=2026-05-14.json"]


# E2E-203 (R-001, UF-209)
@pytest.mark.parametrize("text, names", [("2026-05-01", "init-lake --as-of 2026-05-01"),
                                         ("2026-5-1", "is not a date"), ("2025-12-31", "2025-12-31")])
def test_e2e203_no_curated_file_or_a_bad_date_stops_with_one_line(tmp_path, curated_lake, refused, monkeypatch,
                                                                   capsys, text, names):
    config_file = monitor_project(tmp_path / "project", lake_root(curated_lake))
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--as-of", text) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and "Traceback" not in captured.err
    assert captured.err.startswith("pydantic_agent: error:") and names in captured.err
    assert not (tmp_path / "project" / "monitor").exists() and refused == []


# TC-206 (R-004, D-9, D-11)
def test_tc206_the_saved_file_holds_every_field(april_project, april_15_lake, monkeypatch, capsys):  # noqa: F811
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    capsys.readouterr()
    saved = json.loads(saved_file(april_project, APRIL_15).read_text(encoding="utf-8"))
    previous_start, start, end = MONTHS[APRIL_15]
    assert saved["schema_version"] == 1 and saved["as_of"] == "2026-04-15"
    assert datetime.fromisoformat(saved["ran_at"]).isoformat(timespec="seconds") == saved["ran_at"]
    assert saved["period"] == {"start": start.isoformat(), "end": end.isoformat(), "label": "March 2026"}
    assert saved["previous"] == {"start": previous_start.isoformat(), "end": "2026-02-28", "label": "February 2026"}
    status = april_15_lake.stat()
    assert saved["lake"] == {"name": april_15_lake.name, "size": status.st_size, "modified_ns": status.st_mtime_ns}
    assert saved["settings"] == DEFAULTS
    assert saved["agent"] == "pydantic_agent" and saved["model"] == {}
    assert type(saved["candidates"]) is int and saved["candidates"] >= len(saved["rows"])
    assert type(saved["new_values_left_out"]) is int
    for row in saved["rows"]:
        assert set(row) == ROW_FIELDS
        assert row["why"] == {"state": "not_explained", "text": "", "reason_category": "", "trace": "",
                              "caveats": []}
        if row["share"] == 1:
            assert row["slice"] == "" and row["value_of_slice"] == ""
    assert any(row["slice"] == "" for row in saved["rows"])


# TC-207 (D-9, SA-4, UF-209)
def test_tc207_a_second_run_replaces_the_file_owner_only(april_project, monkeypatch, capsys):
    for _ in range(2):
        assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain",
                           "--as-of", "2026-04-15") == 0
    capsys.readouterr()
    folder = april_project.parent / "monitor"
    assert [path.name for path in folder.iterdir()] == ["as_of=2026-04-15.json"]
    assert stat.S_IMODE(os.stat(saved_file(april_project, APRIL_15)).st_mode) == 0o600


@pytest.mark.parametrize("kind", ["link", "file"])
def test_tc207_a_monitor_folder_that_is_a_link_or_a_file_is_refused(april_project, tmp_path, monkeypatch, capsys,
                                                                    kind):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    folder = april_project.parent / "monitor"
    if kind == "link":
        folder.symlink_to(elsewhere, target_is_directory=True)
    else:
        folder.write_text("not a folder")
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 1
    captured = capsys.readouterr()
    assert captured.err.count("\n") == 1 and "monitor" in captured.err and "Traceback" not in captured.err
    assert list(elsewhere.iterdir()) == []
    assert folder.is_symlink() if kind == "link" else folder.read_text() == "not a folder"


def test_tc207_a_planted_temporary_link_is_left_untouched(april_project, tmp_path, monkeypatch, capsys):
    folder = april_project.parent / "monitor"
    folder.mkdir()
    target = tmp_path / "target.txt"
    target.write_text("keep")
    planted = folder / "as_of=2026-04-15.json.tmp"
    planted.symlink_to(target)
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    capsys.readouterr()
    assert planted.is_symlink() and target.read_text() == "keep"
    assert sorted(path.name for path in folder.iterdir()) == ["as_of=2026-04-15.json", "as_of=2026-04-15.json.tmp"]


def stub_run_metric(monkeypatch, error):
    from harness import metric_query

    real = metric_query.run_metric

    def run(con, request, metrics, as_of, limits):
        if request["metric"] == "refund_rate":
            raise error
        return real(con, request, metrics, as_of, limits)
    monkeypatch.setattr("harness.metric_query.run_metric", run)


def database_error() -> QueryRejected:
    try:
        raise duckdb.IOException("the disk went away")
    except duckdb.IOException as cause:
        error = QueryRejected(f"{type(cause).__name__}: {cause}")
        error.__cause__ = cause
        return error


# TC-208 (command contract, UF-209)
@pytest.mark.parametrize("error, names", [(QueryRejected("no"), "no"), (database_error(), "IOException")])
def test_tc208_a_refused_or_failed_request_saves_nothing(april_project, monkeypatch, capsys, error, names):
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    path = saved_file(april_project, APRIL_15)
    earlier = path.read_bytes()
    capsys.readouterr()
    stub_run_metric(monkeypatch, error)
    assert run_command(monkeypatch, "--config", april_project, "monitor", "--no-explain", "--as-of", "2026-04-15") == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1
    assert captured.err.startswith("pydantic_agent: error:") and names in captured.err
    assert path.read_bytes() == earlier
    assert [item.name for item in path.parent.iterdir()] == [path.name]


# TC-210 (R-001)
def test_tc210_the_docstring_and_the_usage_name_the_command(monkeypatch, capsys):
    import harness.__main__

    assert "monitor [--as-of DATE]" in harness.__main__.__doc__
    assert run_command(monkeypatch, "--help") == 0
    assert "{init-data,init-lake,ask,eval,compare,dashboard,monitor}" in capsys.readouterr().out


# TC-SEC-201 (F-8, SA-8; CWE-552)
def test_tcsec201_the_monitor_folder_is_ignored_and_the_records_are_not():
    lines = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/monitor/" in lines and "monitor/" not in lines
