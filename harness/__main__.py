"""Command line: python -m harness init-data | ask "question" | eval [--repeat N] | compare <old> <new>"""

import argparse
import sys
from pathlib import Path

from harness.app import ask
from harness.compare import CompareError, check_comparable, compare, read_scorecard
from harness.compare_text import render
from harness.config import ConfigError, load_config
from harness.evals import run_evals
from harness.warehouse import build_warehouse


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="harness", description="A data analysis agent harness.")
    parser.add_argument("--config", type=Path, default=Path("harness.toml"))
    parser.add_argument("--model", default="", help="Model profile from harness.toml, e.g. claude or local.")
    parser.add_argument("--model-id", default="", help="Override the profile's model string.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-data", help="Build the sample warehouse.")
    ask_parser = commands.add_parser("ask", help="Ask one question.")
    ask_parser.add_argument("question")
    eval_parser = commands.add_parser("eval", help="Run the golden questions.")
    eval_parser.add_argument("--only", default="", help="Run one question by id.")
    eval_parser.add_argument("--repeat", type=_repeat_count, default=1, metavar="N",
                             help="Run every selected question N times (1 or more).")
    eval_parser.add_argument("--questions", type=Path, default=Path("evals/golden.toml"))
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
    if result.status != "answered":
        print(f"No answer: {result.reason}")
    else:
        answer = result.answer
        print(answer["answer"])
        print(f"\nHeadline: {answer['headline_value']:,}   Evidence: {', '.join(answer['evidence_query_ids'])}")
        for caveat in answer["caveats"]:
            print(f"Caveat: {caveat}")
    print(f"\nSteps {result.steps}, tool calls {result.tool_calls}, warnings {len(result.warnings)}, usage {result.usage}")
    print(f"Trace: {trace_path}")


def _print_comparison(old_path: str, new_path: str) -> int:
    try:
        old, new = read_scorecard(old_path), read_scorecard(new_path)
        check_comparable(old, new)
    except CompareError as error:
        # A refusal reads as one line, in the form a wrong key setup already uses.
        print(f"harness: error: {error}", file=sys.stderr)
        return 2
    print(render(compare(old, new)))
    return 0


def main() -> int:
    args = _parser().parse_args()
    if args.command == "compare":
        # Before load_config: comparing two files needs no config file, profile or key,
        # and load_config stops on an unset key variable (R-006, D2).
        return _print_comparison(args.old, args.new)
    try:
        config = load_config(args.config, args.model, args.model_id)
    except ConfigError as error:
        # A wrong key setup is the error a new user hits first, so it reads as one line, not a traceback (D3).
        print(f"harness: error: {error}", file=sys.stderr)
        return 2
    if args.command == "init-data":
        print(f"Warehouse written to {build_warehouse(config.warehouse_path)}")
        return 0
    if args.command == "ask":
        result, trace_path = ask(config, args.question)
        _print_result(result, trace_path)
        return 0 if result.status == "answered" else 1
    rows = run_evals(config, args.questions, args.only, args.repeat)
    return 0 if rows and all(row.passed for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
