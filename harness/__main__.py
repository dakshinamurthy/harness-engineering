"""Command line: python -m harness init-data | ask "question" | eval"""

import argparse
import sys
from pathlib import Path

from harness.app import ask
from harness.config import load_config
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
    eval_parser.add_argument("--questions", type=Path, default=Path("evals/golden.toml"))
    return parser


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


def main() -> int:
    args = _parser().parse_args()
    config = load_config(args.config, args.model, args.model_id)
    if args.command == "init-data":
        print(f"Warehouse written to {build_warehouse(config.warehouse_path)}")
        return 0
    if args.command == "ask":
        result, trace_path = ask(config, args.question)
        _print_result(result, trace_path)
        return 0 if result.status == "answered" else 1
    grades = run_evals(config, args.questions, args.only)
    return 0 if grades and all(grade.passed for grade in grades) else 1


if __name__ == "__main__":
    sys.exit(main())
