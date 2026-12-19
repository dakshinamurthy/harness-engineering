"""The `[monitor]` table of dashboard.toml is read and checked; the dashboard never reads it (monitor T-002).

TC-211, TC-212, TC-SEC-202, E2E-204, and the arbiter's carried case from T-001: a bad harness.toml or
metrics.toml is exit 2. Expected numbers come from `direct` (I-13).
"""

import json

import pytest

from harness.config import ConfigError
from harness.dashboard_tiles import load_tiles
from harness.monitor_settings import load_monitor_settings
from harness.sql_runner import connect
from tests.dashboard_support import MAY_14, METRICS, dashboard_project, run_command
from tests.monitor_support import APRIL_15, DEFAULTS, april_15_lake, expected_candidates, monitor_project  # noqa: F401

RANGES = {"threshold_percent": (0, 1000), "threshold_points": (0, 100), "min_share_percent": (0, 100),
          "rows_per_metric": (1, 10), "max_rows": (1, 50), "explain_rows": (0, 10)}


# TC-211 (D-8)
def test_tc211_defaults_with_no_file_or_no_table(tmp_path):
    assert vars(load_monitor_settings(tmp_path / "dashboard.toml")) == DEFAULTS
    path = tmp_path / "dashboard.toml"
    path.write_text('[[tile]]\nmetric = "net_revenue"\n', encoding="utf-8")
    assert vars(load_monitor_settings(path)) == DEFAULTS


@pytest.mark.parametrize("key", RANGES)
@pytest.mark.parametrize("end", (0, 1))
def test_tc211_each_value_at_each_end_of_its_range(tmp_path, key, end):
    value = RANGES[key][end]
    path = tmp_path / "dashboard.toml"
    path.write_text(f"[monitor]\n{key} = {value}\n", encoding="utf-8")
    assert vars(load_monitor_settings(path)) == {**DEFAULTS, key: value}


def test_tc211_a_threshold_may_be_a_fraction(tmp_path):
    path = tmp_path / "dashboard.toml"
    path.write_text("[monitor]\nthreshold_percent = 12.5\nthreshold_points = 0.5\n", encoding="utf-8")
    assert vars(load_monitor_settings(path)) == {**DEFAULTS, "threshold_percent": 12.5, "threshold_points": 0.5}


# TC-212 (D-8, P-5)
def test_tc212_the_dashboard_does_not_read_the_table(tmp_path, curated_lake, monkeypatch, capsys):
    tile = '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue in Germany"\nwhere = { country = "DE" }\n'
    config_file = dashboard_project(tmp_path / "project", curated_lake, tile + "[monitor]\nmax_rows = -1\nwhat = 1\n")
    assert run_command(monkeypatch, "--config", config_file, "dashboard", "--as-of", MAY_14.isoformat()) == 0
    captured = capsys.readouterr()
    assert captured.err == "" and "Net revenue in Germany" in \
        (tmp_path / "project" / "dashboards" / "as_of=2026-05-14.html").read_text(encoding="utf-8")
    plain = tmp_path / "plain.toml"
    plain.write_text(tile, encoding="utf-8")
    assert load_tiles(tmp_path / "project" / "dashboard.toml", METRICS) == load_tiles(plain, METRICS)


@pytest.fixture
def april_project(tmp_path, april_15_lake, monkeypatch):  # noqa: F811
    folder = (tmp_path / "project").resolve()
    monkeypatch.chdir(folder.parent)
    return folder, april_15_lake.parent.parent


def monitor_with(april_project, text, monkeypatch) -> int:
    folder, root = april_project
    config_file = monitor_project(folder, root)
    (folder / "dashboard.toml").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15")


# TC-SEC-202 (F-7, SA-7; CWE-20, CWE-843, CWE-1284)
@pytest.mark.parametrize("text, names", [
    ("[monitor]\nexplain_rows = true\n", "explain_rows"),
    ("[monitor]\nthreshold_percent = nan\n", "threshold_percent"),
    ("[monitor]\nthreshold_percent = inf\n", "threshold_percent"),
    # An integer too large for a float: math.isfinite would raise OverflowError (arbiter, T-002).
    ("[monitor]\nthreshold_percent = 1" + "0" * 400 + "\n", "threshold_percent"),
    ("[monitor]\nthreshold_points = -1" + "0" * 400 + "\n", "threshold_points"),
    ("[monitor]\nrows_per_metric = 5.5\n", "rows_per_metric"),
    ("[monitor]\nmax_rows = -1\n", "max_rows"),
    ("[monitor]\nexplain_rows = 11\n", "explain_rows"),
    ('[monitor]\nthreshold_points = "1"\n', "threshold_points"),
    ('[monitor]\n"odd\\u0007key" = 1\n', "'odd\\x07key'"),
    ("monitor = 5\n", "monitor"),
    ("# " + "x" * (256 * 1024) + "\n", "larger than 256 KB"),
    (b"[monitor]\nmax_rows = 4 # \xff\n", "cannot be read"),
])
def test_tcsec202_a_bad_table_is_exit_2_naming_the_key(april_project, monkeypatch, capsys, text, names):
    assert monitor_with(april_project, text, monkeypatch) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and captured.err[:-1].isprintable()
    assert captured.err.startswith("pydantic_agent: error:") and names in captured.err
    assert "Traceback" not in captured.err
    assert not (april_project[0] / "monitor").exists()


def test_tcsec202_the_reader_raises_config_error(tmp_path):
    path = tmp_path / "dashboard.toml"
    path.write_text("[monitor]\nmax_rows = true\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="max_rows"):
        load_monitor_settings(path)


# E2E-204 (R-003, D-7, D-8, UF-205)
def test_e2e204_the_table_changes_what_is_kept(april_project, april_15_lake, monkeypatch, capsys):  # noqa: F811
    folder = april_project[0]
    assert monitor_with(april_project, "[monitor]\nthreshold_percent = 1000\nthreshold_points = 100\n",
                        monkeypatch) == 0
    printed = capsys.readouterr().out.splitlines()
    saved_path = folder / "monitor" / "as_of=2026-04-15.json"
    assert printed == ["Nothing moved by the threshold", str(saved_path)]
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    assert saved["rows"] == [] and saved["candidates"] == 0
    assert saved["settings"] == {**DEFAULTS, "threshold_percent": 1000, "threshold_points": 100}

    assert monitor_with(april_project, "[monitor]\nmax_rows = 4\nrows_per_metric = 1\n", monkeypatch) == 0
    capsys.readouterr()
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    assert len(saved["rows"]) == 4 and len({row["metric"] for row in saved["rows"]}) == 4
    assert saved["settings"] == {**DEFAULTS, "max_rows": 4, "rows_per_metric": 1}
    con = connect(april_15_lake)
    try:
        heaviest = {}
        for row in expected_candidates(con, APRIL_15):
            if row["weight"] > heaviest.get(row["metric"], {"weight": -1})["weight"]:
                heaviest[row["metric"]] = row
    finally:
        con.close()
    four = sorted(heaviest.values(), key=lambda row: -row["weight"])[:4]
    assert [(row["metric"], row["slice"], row["value_of_slice"]) for row in saved["rows"]] == \
        [(row["metric"], row["slice"], row["value_of_slice"]) for row in four]


# Carried from T-001 by the arbiter (progress.yaml A-1): the command contract's exit 2 for a bad project file.
@pytest.mark.parametrize("which", ["harness.toml", "metrics.toml"])
def test_a_bad_harness_or_metrics_file_is_exit_2(april_project, monkeypatch, capsys, which):
    folder, root = april_project
    config_file = monitor_project(folder, root)
    (folder / which).write_text("this is = = not toml\n", encoding="utf-8")
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15") == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 1 and "Traceback" not in captured.err
    assert captured.err.startswith("pydantic_agent: error:") and which in captured.err
    assert not (folder / "monitor").exists()
