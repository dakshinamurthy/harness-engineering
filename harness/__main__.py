"""Command line: python -m harness init-data | init-lake [--as-of DATE] | ask "question" [--as-of DATE] | eval [--repeat N] [--as-of DATE] | compare <old> <new>"""

import argparse
import sys
from pathlib import Path

import duckdb

from harness.app import HARNESS, AgentVersion
from harness.compare import CompareError, check_comparable, compare, read_scorecard
from harness.compare_read import clean
from harness.compare_text import render
from harness.config import ConfigError, load_config
from harness.evals import EvalSetupError, run_evals
from harness.lake import LakeError, build_lake, parse_as_of
from harness.tools import CANNOT_ANSWER
from harness.warehouse import build_warehouse

# Longest printed explanation (security F-1): one or two sentences fit with room to spare.
EXPLANATION_WIDTH = 600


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
