"""The dashboard command writes one page, with no model, key or network (dashboard-tile T-001).

E2E-001 to E2E-006, TC-010, TC-011, TC-013, TC-SEC-07. Each test runs the real command line in process
inside a project folder under tmp_path that reads the session lake.
"""

import hashlib
import os
import socket

import pytest

from tests.dashboard_support import (APRIL_30, MAY_14, REPO, UNSET_KEY, built_page, dashboard_project, lake_root,
                                     read_page, run_command, run_harness)

RUNNERS = {"harness": run_harness, "pydantic_agent": run_command}


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


def refusing(called: list, name: str):
    def refuse(*arguments, **named):
        called.append(name)
        raise AssertionError(f"{name} was called while building the dashboard")
    return refuse


def one_error_line(captured, name: str = "pydantic_agent") -> str:
    assert captured.out == ""
    assert captured.err.count("\n") == 1 and "Traceback" not in captured.err
    assert captured.err.startswith(f"{name}: error:")
    return captured.err


# E2E-001
def test_the_command_writes_a_page_with_a_tile_for_every_metric(monkeypatch, project, capsys):
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    printed = capsys.readouterr()
    page_file = built_page(project, MAY_14)
    assert printed.out.splitlines()[0] == str(page_file)
    assert page_file.is_file()
    assert len(read_page(page_file.read_text(encoding="utf-8")).tiles) == 11
    assert "problem" not in printed.out and printed.err == ""


# E2E-002
def test_without_a_date_the_newest_curated_file_is_used(monkeypatch, project, capsys):
    assert run_command(monkeypatch, "dashboard") == 0
    assert capsys.readouterr().out.splitlines()[0] == str(built_page(project, MAY_14))
    assert [item.name for item in (project / "dashboards").iterdir()] == ["as_of=2026-05-14.html"]


# E2E-003
@pytest.mark.parametrize("text, names", [("2026-05-01", "init-lake --as-of 2026-05-01"),
                                         ("2026-5-1", "is not a date"), ("2025-12-31", "2025-12-31")])
def test_a_date_with_no_curated_file_or_a_bad_date_stops_with_one_line(monkeypatch, project, capsys, text, names):
    assert run_command(monkeypatch, "dashboard", "--as-of", text) == 1
    assert names in one_error_line(capsys.readouterr())
    assert not (project / "dashboards").exists()


# E2E-004
@pytest.mark.parametrize("global_options", [[], ["--model", "nosuch", "--model-id", "x"]])
def test_no_config_profile_model_or_socket_is_used(monkeypatch, project, capsys, global_options):
    called = []
    monkeypatch.setattr("harness.__main__.load_config", refusing(called, "load_config"))
    monkeypatch.setattr("harness.app.open_session", refusing(called, "open_session"))
    monkeypatch.setattr("pydantic_agent.app.open_model", refusing(called, "open_model"))
    monkeypatch.setattr(socket, "socket", refusing(called, "socket.socket"))
    assert run_command(monkeypatch, *global_options, "dashboard", "--as-of", "2026-05-14") == 0
    assert called == [] and UNSET_KEY not in os.environ
    assert built_page(project, MAY_14).is_file() and capsys.readouterr().err == ""


# E2E-005
def test_both_versions_build_the_same_page_but_for_the_command_in_the_header(monkeypatch, project, capsys):
    page_file = built_page(project, MAY_14)
    assert run_harness(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    first = page_file.read_text(encoding="utf-8")
    assert run_command(monkeypatch, "--config", project / "harness.toml", "dashboard", "--as-of", "2026-05-14") == 0
    second = page_file.read_text(encoding="utf-8")
    assert capsys.readouterr().err == ""
    assert "python -m harness dashboard --as-of 2026-05-14" in read_page(first).texts["built"]
    assert "python -m pydantic_agent dashboard --as-of 2026-05-14" in read_page(second).texts["built"]
    assert first.replace("python -m harness dashboard", "python -m pydantic_agent dashboard") == second
    assert "--config" not in first and "--config" not in second


# E2E-006
@pytest.mark.parametrize("file_name, text, names", [
    ("harness.toml", "default_model = \n", ["harness.toml", "line 1"]),
    ("metrics.toml", '[net_revenue]\ndescription = "x"\nunit = "euros"\n', ["metrics.toml", "net_revenue"]),
    ("harness.toml", "[limits]\nmax_stepz = 4\n", ["harness.toml", "max_stepz"]),
])
def test_a_bad_settings_or_metrics_file_stops_with_one_line_and_exit_2(monkeypatch, project, capsys,
                                                                       file_name, text, names):
    (project / file_name).write_text(text)
    assert run_command(monkeypatch, "dashboard") == 2
    line = one_error_line(capsys.readouterr())
    assert all(name in line for name in names)
    assert not (project / "dashboards").exists()


# E2E-006: a missing settings file is the same one line
def test_a_missing_settings_file_stops_with_one_line_and_exit_2(monkeypatch, project, capsys):
    (project / "harness.toml").unlink()
    assert run_command(monkeypatch, "dashboard") == 2
    assert "harness.toml" in one_error_line(capsys.readouterr())
    assert not (project / "dashboards").exists()


# TC-010
def test_the_curated_file_is_only_read_and_opened_once_through_sql_runner(monkeypatch, project, curated_lake):
    import harness.sql_runner as sql_runner

    curated = curated_lake[MAY_14]
    before = (hashlib.sha256(curated.read_bytes()).hexdigest(), curated.stat().st_size)
    opened, real_connect = [], sql_runner.connect

    def spy(path):
        opened.append(path)
        return real_connect(path)

    monkeypatch.setattr(sql_runner, "connect", spy)
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    assert opened == [curated]
    assert (hashlib.sha256(curated.read_bytes()).hexdigest(), curated.stat().st_size) == before


# TC-011
def test_a_second_build_replaces_the_page_and_leaves_one_file(monkeypatch, project, capsys):
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    page_file = built_page(project, MAY_14)
    assert capsys.readouterr().out.splitlines()[0] == str(project / "dashboards" / "as_of=2026-05-14.html")
    page_file.write_bytes(b"an older page")
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    assert [item.name for item in (project / "dashboards").iterdir()] == ["as_of=2026-05-14.html"]
    assert page_file.read_bytes().decode("utf-8").startswith("<!DOCTYPE html>")
    assert "dashboards/" in (REPO / ".gitignore").read_text().splitlines()


# TC-013
@pytest.mark.parametrize("name", ["harness", "pydantic_agent"])
@pytest.mark.parametrize("command", [["ask", "q"], ["eval"]])
@pytest.mark.parametrize("broken", ["not TOML", "missing"])
def test_a_broken_settings_file_is_one_line_for_ask_and_eval_too(monkeypatch, project, capsys, name, command, broken):
    called = []
    monkeypatch.setattr("harness.app.open_session", refusing(called, "open_session"))
    monkeypatch.setattr("pydantic_agent.app.open_model", refusing(called, "open_model"))
    if broken == "missing":
        (project / "harness.toml").unlink()
    else:
        (project / "harness.toml").write_text("default_model = \n")
    assert RUNNERS[name](monkeypatch, *command) == 2
    line = one_error_line(capsys.readouterr(), name)
    assert "harness.toml" in line and called == []


# TC-SEC-07
def test_a_dashboards_folder_that_is_a_link_is_refused(monkeypatch, project, tmp_path, capsys):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (project / "dashboards").symlink_to(elsewhere, target_is_directory=True)
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 1
    assert "dashboards" in one_error_line(capsys.readouterr())
    assert list(elsewhere.iterdir()) == []


# TC-SEC-07
def test_a_dashboards_that_is_a_file_is_refused(monkeypatch, project, capsys):
    (project / "dashboards").write_text("not a folder")
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 1
    assert "dashboards" in one_error_line(capsys.readouterr())
    assert (project / "dashboards").read_text() == "not a folder"


def fail_with_os_error(*arguments, **named):
    raise OSError("the disk is full")


# TC-SEC-07
@pytest.mark.parametrize("broken", ["harness.dashboard_page.render_page", "os.replace"])
def test_a_failed_build_keeps_the_old_page_and_leaves_no_temporary_file(monkeypatch, project, capsys, broken):
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
    page_file = built_page(project, MAY_14)
    old_page = page_file.read_bytes()
    capsys.readouterr()
    monkeypatch.setattr(broken, fail_with_os_error)
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 1
    assert "OSError" in one_error_line(capsys.readouterr())
    assert page_file.read_bytes() == old_page
    assert [item.name for item in (project / "dashboards").iterdir()] == ["as_of=2026-05-14.html"]


# TC-SEC-07
def test_the_page_is_named_for_the_date_of_the_curated_file_it_read(monkeypatch, project, curated_lake, capsys):
    assert run_command(monkeypatch, "dashboard") == 0
    assert run_command(monkeypatch, "dashboard", "--as-of", "2026-04-30") == 0
    names = sorted(item.name for item in (project / "dashboards").iterdir())
    assert names == ["as_of=2026-04-30.html", "as_of=2026-05-14.html"]
    assert names == sorted(f"{path.stem}.html" for path in curated_lake.values())
    assert built_page(project, APRIL_30).is_file() and not (lake_root(curated_lake) / "dashboards").exists()
