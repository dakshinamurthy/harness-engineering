"""The monitor command: find what moved last month, save the rows for the as-of date, print them.

Design: .sdlc/monitor/technical-design.md D-1, D-9, D-13, "Command contract"; plan P-1, P-14. Like `dashboard`,
it is dispatched before `load_config` and reads settings only, so `--no-explain` needs no model profile and
no key. Explaining rows through the agent is monitor T-006; until then every row is saved not explained.
"""

import sys
from datetime import datetime
from pathlib import Path

import duckdb

from harness import metric_query, sql_runner
from harness.app import AgentVersion
from harness.config import ConfigError, load_settings
from harness.dashboard_periods import Period, last_complete_month
from harness.lake import LakeError, curated_file, parse_as_of
from harness.metrics import load_metrics
from harness.monitor_file import MonitorFileError, save
from harness.monitor_rows import Found, find_rows
from harness.monitor_settings import load_monitor_settings
from harness.monitor_shape import Expected, Month, Row, Saved
from harness.sql_runner import QueryRejected

NO_ROWS = "Nothing moved by the threshold"


def run_monitor(version: AgentVersion, args) -> int:
    """Find, save and print the rows; the exit code of the command contract."""
    name = version.name
    try:
        path, found, period = _find_and_save(version, args)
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
    _print_rows(found, period)
    print(path)
    return 0


def _find_and_save(version: AgentVersion, args) -> tuple[Path, Found, Period]:
    # Settings only (D-13, P-1): no model profile is resolved and no key is read to find the rows.
    settings = load_settings(args.config)
    # Parsed before any path is built, so only a date object reaches a file name (SA-4).
    as_of = parse_as_of(args.as_of) if args.as_of else None
    curated, as_of = curated_file(settings.lake_root, as_of)
    metrics = load_metrics(settings.root / "metrics.toml")
    # Read before the curated file is opened: a bad [monitor] table is exit 2 with nothing saved (SA-7).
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
        candidates=found.candidates, new_values_left_out=found.new_values_left_out, rows=tuple(found.rows))
    return _save(settings.root, saved, expected), found, period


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


def _print_rows(found: Found, period: Period) -> None:
    if not found.rows:
        print(NO_ROWS)
    for number, row in enumerate(found.rows, start=1):
        # P-14 f: "N. <metric> · <where> · <month before> → <month> · <change> · <state>".
        months = f"{_amount(row.previous_value, row.unit)} → {_amount(row.value, row.unit)}"
        print(f"{number}. {row.metric} · {_where(row)} · {months} · {_change(row)} · "
              f"{row.why.state.replace('_', ' ')}")


def _where(row: Row) -> str:
    return f"{row.slice} = {row.value_of_slice}" if row.slice else "whole metric"


def _amount(value, unit: str) -> str:
    if value is None:
        return "No rows"
    if unit == "percent":
        return f"{value:.2f}%"
    if unit == "count" and float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def _change(row: Row) -> str:
    if row.unit == "percent":
        return f"{row.change:+.1f} points"
    return f"{row.percent_change:+.1f}%"
