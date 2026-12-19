"""Command line: python -m harness init-data | init-lake [--as-of DATE] | ask "question" [--as-of DATE] | eval [--repeat N] [--as-of DATE] | compare <old> <new> | dashboard [--as-of DATE] | monitor [--as-of DATE] [--no-explain] [--golden FILE]"""

import argparse
import sys
from pathlib import Path

import duckdb

from harness import dashboard_page, sql_runner
from harness.app import HARNESS, AgentVersion
from harness.compare import CompareError, check_comparable, compare, read_scorecard
from harness.compare_read import clean
from harness.compare_text import render
from harness.config import ConfigError, load_config, load_settings
from harness.dashboard import BuildContext, Dashboard, build_dashboard, problem_count, trend_failure_count
from harness.dashboard_moved import Moved, moved_first, printed_line, read_moved
from harness.dashboard_tiles import load_tiles
from harness.evals import EvalSetupError, run_evals
from harness.lake import LakeError, build_lake, curated_file, parse_as_of
from harness.metrics import load_metrics
from harness.monitor import run_monitor
from harness.tools import CANNOT_ANSWER
from harness.warehouse import build_warehouse

# Longest printed explanation (security F-1): one or two sentences fit with room to spare.
EXPLANATION_WIDTH = 600
# Longest line for an ignored dashboard.toml entry: the metric layer's longest sentence names every metric.
IGNORED_ENTRY_WIDTH = 600


def _parser(name: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=name, description="A data analysis agent harness.")
    parser.add_argument("--config", type=Path, default=Path("harness.toml"))
    parser.add_argument("--model", default="", help="Model profile from harness.toml, e.g. claude or local.")
    parser.add_argument("--model-id", default="", help="Override the profile's model string.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-data", help="Build the sample warehouse.")
    lake_parser = commands.add_parser("init-lake", help="Build the lake: raw, cleaned and curated layers.")
    lake_parser.add_argument("--as-of", default="", metavar="DATE",
                             help="Show the business as of this day (YYYY-MM-DD). Default: the last arrival day.")
    ask_parser = commands.add_parser("ask", help="Ask one question.")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--as-of", default="", metavar="DATE",
                            help="Answer from the curated file of this day (YYYY-MM-DD). Default: the newest.")
    eval_parser = commands.add_parser("eval", help="Run the golden questions.")
    eval_parser.add_argument("--only", default="", help="Run one question by id.")
    eval_parser.add_argument("--repeat", type=_repeat_count, default=1, metavar="N",
                             help="Run every selected question N times (1 or more).")
    eval_parser.add_argument("--questions", type=Path, default=Path("evals/golden.toml"))
    eval_parser.add_argument("--as-of", default="", metavar="DATE",
                             help="Date for questions without their own as_of (YYYY-MM-DD). Default: the newest file.")
    compare_parser = commands.add_parser("compare", help="Show what changed between two scorecards.")
    compare_parser.add_argument("old", help="The baseline scorecard file.")
    compare_parser.add_argument("new", help="The scorecard file to compare with it.")
    dashboard_parser = commands.add_parser("dashboard", help="Write the dashboard page: a tile for every metric.")
    dashboard_parser.add_argument("--as-of", default="", metavar="DATE",
                                  help="Build from the curated file of this day (YYYY-MM-DD). Default: the newest.")
    monitor_parser = commands.add_parser("monitor", help="Find and save what moved last month, metric by metric.")
    monitor_parser.add_argument("--as-of", default="", metavar="DATE",
                                help="Compare from the curated file of this day (YYYY-MM-DD). Default: the newest.")
    monitor_parser.add_argument("--no-explain", action="store_true", help="Save the rows without asking the agent.")
    monitor_parser.add_argument("--golden", type=Path, default=None, metavar="FILE",
                                help="Ask the golden questions in FILE and record each answer in evals/results/.")
    return parser


def _repeat_count(text: str) -> int:
    # Refused while parsing, so a bad value stops before the config or any model is loaded (D4).
    if not text.isascii() or not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number of 1 or more")
    return int(text)


def _print_result(result, trace_path: Path) -> None:
    print()
    if result.status == "answered":
        answer = result.answer
        print(answer["answer"])
        print(f"\nHeadline: {answer['headline_value']:,}   Evidence: {', '.join(answer['evidence_query_ids'])}")
        for caveat in answer["caveats"]:
            print(f"Caveat: {caveat}")
    elif result.status == CANNOT_ANSWER:
        _print_cannot_answer(result.answer)
    else:
        print(f"No answer: {result.reason}")
    print(f"\nSteps {result.steps}, tool calls {result.tool_calls}, warnings {len(result.warnings)}, usage {result.usage}")
    print(f"Trace: {trace_path}")


def _print_cannot_answer(answer: dict) -> None:
    # The explanation is the model's own text and is printed only here: cleaned and cut, so it cannot redraw
    # the terminal or forge a headline (cant-tell-answers D-12, security F-1). The trace keeps the full text.
    # The harness's own date is taken off before the cut and put back after it, so a long explanation
    # still shows its as-of date (D-12 as amended 2026-12-14).
    stamp = f" As of {answer['as_of']}."
    explanation = clean(answer["explanation"].removesuffix(stamp), limit=EXPLANATION_WIDTH)
    print(f"Can't tell ({answer['reason_category']}): {explanation}{stamp}")
    cited = answer.get("evidence_query_ids", [])
    if cited:
        print(f"\nEvidence: {', '.join(cited)}")


def _print_comparison(name: str, old_path: str, new_path: str) -> int:
    try:
        old, new = read_scorecard(old_path), read_scorecard(new_path)
        check_comparable(old, new)
    except CompareError as error:
        # A refusal reads as one line, in the form a wrong key setup already uses.
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    print(render(compare(old, new)))
    return 0


def _init_lake(name: str, lake_root: Path, as_of_text: str) -> int:
    try:
        # Parsed before the build, so a bad date writes nothing (R-008, D-10).
        as_of = parse_as_of(as_of_text) if as_of_text else None
        # metric-layer D-5: [lake] root, the same folder ask reads.
        curated_file = build_lake(lake_root, as_of)
    except LakeError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 1
    except (OSError, duckdb.Error) as error:
        # A full disk or an unreadable file still reads as one line; the type name keeps it
        # distinguishable from a refused date. Anything else is a bug and keeps its traceback.
        print(f"{name}: error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"Lake written to {curated_file}")
    return 0


def _dashboard(name: str, args) -> int:
    """Write the dashboard page and print its path (dashboard-tile command contract)."""
    try:
        page_file, dashboard, moved = _build_dashboard_page(name, args)
    except ConfigError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    except (LakeError, dashboard_page.PageError) as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 1
    except (OSError, duckdb.Error) as error:
        # A page that cannot be written or a file that will not open is one line with its kind, as for
        # init-lake. A tile whose query is refused or fails is not an error here: it is that tile's own
        # state on the page, and harness/dashboard.py prints a failure's detail where it catches it (N-4).
        print(f"{name}: error: {type(error).__name__}: {error}".replace("\n", " "), file=sys.stderr)
        return 1
    for entry in dashboard.ignored:
        # PA-1, PA-9: one line per ignored entry, on the error stream so the first line of output stays the
        # page's path. The reason can echo the file's own text, so it is cleaned and cut (security review F-4).
        line = f"{name}: dashboard.toml entry {entry.position} ignored: {entry.reason}"
        print(clean(line, limit=IGNORED_ENTRY_WIDTH), file=sys.stderr)
    print(page_file)
    if printed_line(moved):
        # monitor P-8: an unreadable or out-of-date saved file is one line after the path; still exit 0 (I-7).
        print(printed_line(moved))
    problems = problem_count(dashboard.results)
    if problems:
        # PA-4: after the path, so the first line of output stays the page's path (R-001); still exit 0 (R-008).
        print("1 tile has a problem" if problems == 1 else f"{problems} tiles have a problem")
    failed_trends = trend_failure_count(dashboard.results)
    if failed_trends:
        # chart-output D-12: after the tile-problem line; a trend that fails never changes the exit code (N-1).
        print("1 trend could not be drawn" if failed_trends == 1 else f"{failed_trends} trends could not be drawn")
    return 0


def _build_dashboard_page(name: str, args) -> tuple[Path, Dashboard, Moved]:
    """Build and write the page; returns its path, what was built and the monitor's saved rows as read."""
    # Settings only (D-2): no model profile is resolved and no key is read; --model is ignored.
    settings = load_settings(args.config)
    # Parsed before any path is built, so only a date object reaches the file name (SA-6).
    as_of = parse_as_of(args.as_of) if args.as_of else None
    curated, as_of = curated_file(settings.lake_root, as_of)
    metrics = load_metrics(settings.root / "metrics.toml")
    tiles = load_tiles(settings.root / "dashboard.toml", metrics)
    # The one place the curated file is opened, read-only and confined (security review F-9).
    con = sql_runner.connect(curated)
    try:
        dashboard = build_dashboard(con, tiles, metrics, BuildContext(as_of, settings.limits, curated.name))
    finally:
        con.close()
    # monitor P-2: dashboard.py is not changed; the saved rows are read here and handed to the page.
    moved = read_moved(settings.root, curated, as_of, metrics)
    # monitor D-20: the tiles of metrics with a row come first; with none the order is the build's own.
    dashboard = moved_first(dashboard, moved)
    page = dashboard_page.render_page(dashboard, metrics, name, moved)
    return dashboard_page.write_page(settings.root, as_of, page), dashboard, moved


def _ask(version: AgentVersion, config, question: str, as_of_text: str) -> int:
    name = version.name
    try:
        # Parsed before any path is built; a missing curated file or a bad metrics.toml
        # stops here, before any model session (D-5, E2E-002, E2E-005).
        as_of = parse_as_of(as_of_text) if as_of_text else None
        result, trace_path = version.ask(config, question, as_of=as_of)
    except LakeError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 1
    except ConfigError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    _print_result(result, trace_path)
    # A can't-tell answer is a valid answer, not a failure (D-12).
    return 0 if result.status in ("answered", CANNOT_ANSWER) else 1


def main(version: AgentVersion = HARNESS) -> int:
    """Run the command line for one agent version; the usage line and every error line carry its name
    (pydantic-agent design D-3)."""
    name = version.name
    args = _parser(name).parse_args()
    if args.command == "compare":
        # Before load_config: comparing two files needs no config file, profile or key,
        # and load_config stops on an unset key variable (R-006, D2).
        return _print_comparison(name, args.old, args.new)
    if args.command == "dashboard":
        # Before load_config: the dashboard calls no model, and load_config stops on a profile
        # whose key variable is unset (dashboard-tile D-2, spec N-1).
        return _dashboard(name, args)
    if args.command == "monitor":
        # Before load_config, as dashboard: rows are found with settings only, and a profile is loaded
        # only to explain them (monitor D-13, P-1).
        return run_monitor(version, args)
    try:
        config = load_config(args.config, args.model, args.model_id)
    except ConfigError as error:
        # A wrong key setup is the error a new user hits first, so it reads as one line, not a traceback (D3).
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    if args.command == "init-data":
        print(f"Warehouse written to {build_warehouse(config.warehouse_path)}")
        return 0
    if args.command == "init-lake":
        return _init_lake(name, config.lake_root, args.as_of)
    if args.command == "ask":
        return _ask(version, config, args.question, args.as_of)
    return _eval(version, config, args)


def _eval(version: AgentVersion, config, args) -> int:
    name = version.name
    try:
        # Parsed before any path is built; a missing curated file stops before a scorecard is claimed (E2E-007).
        as_of = parse_as_of(args.as_of) if args.as_of else None
        rows = run_evals(config, args.questions, args.only, args.repeat, as_of, version=version)
    except (LakeError, EvalSetupError) as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 1
    except ConfigError as error:
        # A bad metrics.toml reads as one line, as it does for ask (UF-007, review CR-2).
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    return 0 if rows and all(row.passed for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
