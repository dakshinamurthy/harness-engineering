"""Smoke-flow helper for verify run-1 of cant-tell-answers. Not a test and not production code.

Runs the real `harness` command line with the model replaced by the scripted model the tests
already use, so no model is called. Usage, from the worktree root:

    PYTHONPATH=. python smoke_driver.py questions PROJECT
    PYTHONPATH=. python smoke_driver.py expected PROJECT GOLDEN_FILE
    PYTHONPATH=. python smoke_driver.py scripted MODE PROJECT <harness arguments...>
    PYTHONPATH=. python smoke_driver.py old-copy NEW_SCORECARD TARGET
"""

import json
import sys
from pathlib import Path

from harness.__main__ import main
from harness.config import load_config
from harness.evals import expected_value, load_questions


def show_questions(project: Path) -> int:
    from harness.evals import check_questions  # not in the main checkout, which `expected` also runs on

    questions = load_questions(project / "evals" / "golden.toml")
    check_questions(questions)
    marked = [question["id"] for question in questions if question.get("unanswerable") is True]
    print(f"{len(questions)} questions, {len(marked)} unanswerable: {', '.join(marked)}")
    return 0


def show_expected(project: Path, golden: Path) -> int:
    config = load_config(project / "harness.toml", "local")
    for question in load_questions(golden):
        if "expected" in question:
            print(f"{question['id']} {expected_value(config, question)!r}")
    return 0


def _turns(mode: str, project: Path):
    """The scripted runs for a mode, built with the tests' own helpers on the project's curated files."""
    from harness.models import ModelUnavailable
    from tests import test_eval_scorecard
    from tests.test_eval_cli import cant_tell
    from tests.test_eval_outcomes import decline
    from tests.test_eval_scorecard import GOLDEN, right_answer, wrong_answer

    curated = project / "data" / "lake" / "curated"
    test_eval_scorecard.LAKE.update({path.stem.removeprefix("as_of="): path for path in curated.glob("*.duckdb")})
    if mode == "decline":
        return lambda question: cant_tell()
    if mode == "all-right":
        answers = {question["question"]: cant_tell() if "unanswerable" in question else right_answer(question["id"])
                   for question in load_questions(GOLDEN)}
        return lambda question: answers[question]
    # mixed: emea-march three times, then emea-profit-march three times; every outcome at least once.
    runs = [right_answer("emea-march"), wrong_answer(), decline(),
            decline(), [ModelUnavailable("server down")], wrong_answer()]
    return lambda question: runs.pop(0)


def scripted(mode: str, project: Path, arguments: list) -> int:
    import harness.app
    from tests.test_loop import ScriptedSession

    turns_for = _turns(mode, project)
    harness.app.open_session = lambda profile, system, tools, question: ScriptedSession(turns_for(question))
    sys.argv = ["harness", *arguments]
    return main()


def old_copy(new: Path, target: Path) -> int:
    """A scorecard as the code before this feature wrote it (as tests/test_scorecard_outcomes.py makes one)."""
    card = json.loads(new.read_text())
    card["setup"]["graded_on"] = "headline_value"
    for row in card["runs"]:
        del row["outcome"], row["reason_category"]
        if row["expected"] is None:
            row["expected"] = row["headline_value"] = 1.0
    for tally in (card["summary"]["overall"], *card["summary"]["per_question"].values()):
        tally.pop("outcomes", None)
    target.write_text(json.dumps(card))
    return 0


if __name__ == "__main__":
    command, rest = sys.argv[1], sys.argv[2:]
    if command == "questions":
        sys.exit(show_questions(Path(rest[0])))
    if command == "expected":
        sys.exit(show_expected(Path(rest[0]), Path(rest[1])))
    if command == "scripted":
        sys.exit(scripted(rest[0], Path(rest[1]), rest[2:]))
    sys.exit(old_copy(Path(rest[0]), Path(rest[1])))
