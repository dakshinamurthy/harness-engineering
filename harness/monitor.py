"""The monitor command: find what moved last month, save the rows for the as-of date, print them.

Design: .sdlc/monitor/technical-design.md D-1, D-9, D-13, "Command contract"; plan P-1, P-14. Like `dashboard`,
it is dispatched before `load_config` and reads settings only, so `--no-explain` needs no model profile and
no key. A version that explains rows (D-12) is asked about the first rows only after they are found and saved
once; the model profile is loaded only then (P-1, F-15).
"""

import sys
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

import duckdb

from harness import metric_query, sql_runner
from harness.app import AgentVersion
from harness.config import Config, ConfigError, load_settings
from harness.dashboard_periods import last_complete_month
from harness.lake import LakeError, curated_file, parse_as_of
from harness.metrics import load_metrics
from harness.monitor_file import MonitorFileError, save
from harness.monitor_golden import run_golden
from harness.monitor_rows import find_rows
from harness.monitor_settings import load_monitor_settings
from harness.monitor_shape import MODEL_TEXT, Expected, Month, Row, Saved, where_words
from harness.monitor_why import amount_words, explain, load_profile, most_model_calls, plan
from harness.sql_runner import QueryRejected

NO_ROWS = "Nothing moved by the threshold"
# D-12, UF-203: the first version finds and saves the rows but explains none.
FROM_HARNESS = "Rows are not explained from python -m harness. Run: python -m pydantic_agent monitor --as-of {as_of}"


@dataclass(frozen=True)
class Run:
    """One monitor run once its rows are found: what both saves need, and how many rows to explain."""
    root: Path
    saved: Saved
    expected: Expected
    raw_values: list
    explain_rows: int


def run_monitor(version: AgentVersion, args) -> int:
    """Find, save and print the rows; the exit code of the command contract."""
    if args.golden:
        # D-22: the golden run finds no rows and writes no monitor file.
        return run_golden(version, args)
    name = version.name
    try:
        path, rows = _monitor(version, args)
    except ConfigError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    except (LakeError, QueryRejected, MonitorFileError) as error:
        # A refused or failed request saves nothing: a partial table would mislead (command contract).
        print(f"{name}: error: {error}".replace("\n", " "), file=sys.stderr)
        return 1
    except (OSError, duckdb.Error) as error:
        # A file that will not open or cannot be written is one line with its kind, as for dashboard.
        print(f"{name}: error: {type(error).__name__}: {error}".replace("\n", " "), file=sys.stderr)
        return 1
    _print_rows(rows)
    print(path)
    return 0


def _monitor(version: AgentVersion, args) -> tuple[Path, tuple]:
    """Find the rows, save them, and when this version explains rows, ask about the first and save again."""
    run = _find(version, args)
    saved = run.saved
    if args.no_explain or not version.explains_rows:
        if not args.no_explain:
            print(FROM_HARNESS.format(as_of=saved.as_of))
        return _save(run.root, saved, run.expected), saved.rows
    months = (saved.previous.label, saved.period.label)
    asking = plan(list(saved.rows), run.raw_values, months, run.explain_rows)
    saved = replace(saved, rows=_with_whys(saved.rows, asking.unsent))
    if not asking.sends:
        return _save(run.root, saved, run.expected), saved.rows
    # P-1, F-15: the profile only now, and before the first save, so an unset key saves nothing (exit 2).
    config = _profile(args)
    saved = replace(saved, model={"name": config.model.name, "model": config.model.model})
    _save(run.root, saved, run.expected)
    rows = "1 row" if len(asking.sends) == 1 else f"{len(asking.sends)} rows"
    print(f"Asking the agent about {rows} with {config.model.name} ({config.model.model}); "
          f"at most {most_model_calls(len(asking.sends), config.limits)} model calls.")
    whys = _whys(version, config, asking.sends, replace(run, saved=saved))
    saved = replace(saved, rows=_with_whys(saved.rows, whys))
    return _save(run.root, saved, run.expected), saved.rows


def _whys(version: AgentVersion, config: Config, sends: list, run: Run) -> dict:
    """Each asked row's "why" by row number. A config or lake error still stops the command, but only after the
    whys finished so far are saved over `run.saved`: those runs were paid for (review CR-2)."""
    whys = {}
    try:
        for number, why in explain(version, config, sends, date.fromisoformat(run.saved.as_of)):
            whys[number] = why
    except (ConfigError, LakeError):
        _save(run.root, replace(run.saved, rows=_with_whys(run.saved.rows, whys)), run.expected)
        raise
    return whys


def _find(version: AgentVersion, args) -> Run:
    # Settings only (D-13, P-1): no model profile is resolved and no key is read to find the rows.
    settings = load_settings(args.config)
    # Parsed before any path is built, so only a date object reaches a file name (SA-4).
    as_of = parse_as_of(args.as_of) if args.as_of else None
    # P-1's order: the curated file is found before metrics.toml and [monitor] are read, so with no lake a bad
    # table is the missing lake's exit 1; a bad table with a lake is exit 2 before any request (SA-7, arbiter A-2).
    curated, as_of = curated_file(settings.lake_root, as_of)
    metrics = load_metrics(settings.root / "metrics.toml")
    monitor_settings = load_monitor_settings(settings.root / "dashboard.toml")
    period = last_complete_month(as_of)
    con = sql_runner.connect(curated)
    try:
        # Looked up on the module at each call, so every number goes through the metric layer's own entry (ADR 0005).
        found = find_rows(lambda request: metric_query.run_metric(con, request, metrics, as_of, settings.limits),
                          metrics, period, monitor_settings)
    finally:
        con.close()
    # The read-back before the move checks the file against these, as the dashboard will (SA-4).
    expected = Expected(as_of=as_of, metrics=metrics,
                        period=Month(period.start.isoformat(), period.end.isoformat(), period.label),
                        previous=Month(period.previous_start.isoformat(), period.previous_end.isoformat(),
                                       period.previous_label))
    saved = Saved(
        as_of=as_of.isoformat(), ran_at=datetime.now().isoformat(timespec="seconds"),
        period=expected.period, previous=expected.previous, lake=_lake_stamp(curated),
        settings=monitor_settings.as_record(), agent=version.name,
        candidates=found.candidates, new_values_left_out=found.new_values_left_out, rows=tuple(found.rows),
        blank_values_left_out=found.blank_values_left_out)
    return Run(settings.root, saved, expected, found.raw_values, monitor_settings.explain_rows)


def _profile(args) -> Config:
    config = load_profile(args)
    # The saved file holds the profile's name and model only in this form (P-14 b); refuse here, before any
    # save, with a reason the user can act on, rather than a read-back failure that does not name it.
    if not (MODEL_TEXT.fullmatch(config.model.name) and MODEL_TEXT.fullmatch(config.model.model)):
        raise ConfigError("the profile's name and model must each be 1 to 80 letters, digits or . _ : / -; "
                          "rename it in harness.toml or pass --model-id")
    return config


def _with_whys(rows: tuple, whys: dict) -> tuple:
    """The rows in their places, each with its new "why" by row number; the rest as they were (N-3)."""
    return tuple(replace(row, why=whys[number]) if number in whys else row
                 for number, row in enumerate(rows, start=1))


def _save(root: Path, saved: Saved, expected: Expected) -> Path:
    try:
        return save(root, saved, expected)
    except ValueError as error:
        # SA-4: json refuses a number that is not finite (allow_nan=False); the earlier file stays as it was.
        raise MonitorFileError(f"the rows hold a number the saved file cannot hold ({error}); "
                               "nothing was saved") from None


def _lake_stamp(curated: Path) -> dict:
    """D-11: the dashboard compares this stamp with the curated file it builds from."""
    status = curated.stat()
    return {"name": curated.name, "size": status.st_size, "modified_ns": status.st_mtime_ns}


def _print_rows(rows: tuple) -> None:
    if not rows:
        print(NO_ROWS)
    for number, row in enumerate(rows, start=1):
        # P-14 f: "N. <metric> · <where> · <month before> → <month> · <change> · <state>".
        months = f"{amount_words(row.previous_value, row.unit)} → {amount_words(row.value, row.unit)}"
        print(f"{number}. {row.metric} · {where_words(row)} · {months} · {_change(row)} · "
              f"{row.why.state.replace('_', ' ')}")


def _change(row: Row) -> str:
    if row.unit == "percent":
        return f"{row.change:+.1f} points"
    # Review CR-13: the saved percent is divided by the month before as it is, so from a negative amount its sign
    # is not the change's; the printed line takes the change's sign, as the card's badge does.
    percent = abs(row.percent_change) if row.change >= 0 else -abs(row.percent_change)
    return f"{percent:+.1f}%"
