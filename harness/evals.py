"""Golden-question evals: run each question, grade how the run finished, write the scorecard.

A run is graded by rule into one of five outcomes: the headline number of an answerable question,
or a can't-tell finish for one marked unanswerable (cant-tell-answers R-009). That is deliberately
strict and cheap. The trace of each run holds the rest (every turn and tool call) for comparing models.
"""

import tomllib
from datetime import date, datetime
from functools import partial
from pathlib import Path
from typing import Callable

from harness.app import HARNESS, AgentVersion
from harness.config import Config
from harness.lake import LakeError, curated_file, parse_as_of
from harness.loop import RunResult
from harness.metric_query import run_metric
from harness.metrics import load_metrics
from harness.scorecard import OUTCOMES, RunRow, claim, finish, scorecard_path, setup_record
from harness.sql_runner import QueryRejected, connect
from harness.tools import CANNOT_ANSWER

PASSING = ("correct", "declined_rightly")


class EvalSetupError(ValueError):
    """A golden question that cannot be graded; the message is one line naming it (review CR-2)."""


def load_questions(path: Path) -> list:
    return tomllib.loads(path.read_text())["question"]


def select_questions(path: Path, only: str) -> list:
    questions = [question for question in load_questions(path) if not only or question["id"] == only]
    if not questions:
        wanted = f"with id '{only}' " if only else ""
        raise ValueError(f"No question {wanted}in {path}; nothing was run.")
    return questions


def check_questions(questions: list) -> None:
    """Each question has a request for its number or the unanswerable mark, never both or neither (D-13)."""
    for question in questions:
        mark = question.get("unanswerable", False)
        # The mark decides which finish passes, so it is read by type and the table by its key: in Python
        # 1 == True, and an empty [question.expected] is falsy (security-review.md F-4).
        if not isinstance(mark, bool):
            raise EvalSetupError(f"Question '{question['id']}': unanswerable must be true or false. Nothing was run.")
        if mark and "expected" in question:
            raise EvalSetupError(f"Question '{question['id']}' has both [question.expected] and "
                                 "unanswerable = true; keep one. Nothing was run.")
        if not mark and "expected" not in question:
            raise EvalSetupError(f"Question '{question['id']}' has neither [question.expected] nor "
                                 "unanswerable = true; add one. Nothing was run.")


def _unanswerable(question: dict) -> bool:
    return question.get("unanswerable") is True


def with_as_of(questions: list, flag: date | None) -> tuple[list, bool]:
    """Each question with its date: its own `as_of` wins, the flag fills only the rest (D-4).

    Returns the questions (copies, `as_of` a date or None for the newest file) and whether the flag
    was given but every question had its own date, so the caller can say it was ignored.
    """
    dated = [{**question, "as_of": _own_as_of(question) or flag} for question in questions]
    ignored = flag is not None and all(_own_as_of(question) for question in questions)
    return dated, ignored


def _own_as_of(question: dict) -> date | None:
    text = question.get("as_of")
    if text is None:
        return None
    if not isinstance(text, str):
        raise LakeError(f"Question '{question['id']}' has as_of {text!r}; write it as \"YYYY-MM-DD\"")
    return parse_as_of(text)


def lake_files(config: Config, questions: list) -> dict:
    """Each question's curated file and its date, found before anything is claimed (R-011, E2E-007)."""
    return {question["id"]: curated_file(_lake_root(config), question.get("as_of")) for question in questions}


def _lake_root(config: Config) -> Path:
    return config.lake_root or config.root / "data" / "lake"


def expected_value(config: Config, question: dict) -> float:
    """The graded figure: the question's metric request on its own curated file, the `pick` cell of it (D-6)."""
    as_of = question["as_of"] if isinstance(question.get("as_of"), date) else _own_as_of(question)
    path, as_of = curated_file(_lake_root(config), as_of)
    request = {key: value for key, value in question["expected"].items() if key != "pick"}
    metrics = load_metrics(config.root / "metrics.toml")
    con = connect(path)
    try:
        result = run_metric(con, request, metrics, as_of, config.limits)
    except QueryRejected as refused:
        raise EvalSetupError(f"Question '{question['id']}': its expected request was refused: {refused}") from None
    finally:
        con.close()
    return _picked(question, result.columns, result.rows)


def _picked(question: dict, columns: list, rows: list) -> float:
    pick = question["expected"].get("pick", {})
    wanted, column = pick.get("row", {}), pick.get("column", "value")
    unknown = [name for name in [*wanted, column] if name not in columns]
    if unknown:
        raise EvalSetupError(f"Question '{question['id']}': its pick names {', '.join(unknown)}, "
                             f"not a column of the result ({', '.join(columns)}); nothing was run.")
    matching = [row for row in rows if all(row[columns.index(name)] == value for name, value in wanted.items())]
    if len(matching) != 1:
        raise EvalSetupError(f"Question '{question['id']}': its pick matches {len(matching)} rows, not 1; "
                             "nothing was run.")
    cell = matching[0][columns.index(column)]
    if cell is None:
        raise EvalSetupError(f"Question '{question['id']}': its pick cell {column} is empty; nothing was run.")
    return float(cell)


def is_match(expected: float, got: float, question: dict) -> bool:
    if question.get("compare") == "abs":
        expected, got = abs(expected), abs(got)
    return abs(expected - got) <= question["tolerance"] * max(abs(expected), 1e-9)


def outcome_of(question: dict, expected: float | None, result: RunResult) -> str:
    """One of scorecard.OUTCOMES, from how the run finished and whether the question can be answered (D-15)."""
    if result.status == CANNOT_ANSWER:
        return "declined_rightly" if _unanswerable(question) else "declined_wrongly"
    if result.status != "answered":
        return "failed"
    # Before is_match, which reads the tolerance an unanswerable question does not have (security F-4).
    if _unanswerable(question):
        return "wrong_number"
    got = result.answer.get("headline_value")
    return "correct" if got is not None and is_match(expected, float(got), question) else "wrong_number"


def grade_one(ask: Callable[..., tuple], question: dict, expected: float | None, repeat: int) -> RunRow:
    """One run of a question, on the curated file of its `as_of` (a date by now, from lake_files).

    `ask` is the version's, already bound to the config (pydantic-agent design D-3).
    """
    # The id is in the label because the trace's own slug is cut short, so two long questions could share it (R-012).
    label = f"{question['id']}-r{repeat}"
    result, trace_path = ask(question["question"], echo=False, trace_label=label, as_of=question["as_of"])
    got = result.answer.get("headline_value") if result.status == "answered" else None
    outcome = outcome_of(question, expected, result)
    return RunRow(
        question_id=question["id"], repeat=repeat, passed=outcome in PASSING, expected=expected, headline_value=got,
        steps=result.steps, tool_calls=result.tool_calls, warnings=len(result.warnings),
        rejected_answers=result.rejected_answers, tool_errors=result.tool_errors,
        recovered_tool_calls=result.recovered_tool_calls,
        input_tokens=result.usage.get("input_tokens"), output_tokens=result.usage.get("output_tokens"),
        seconds=round(result.seconds, 3), failure_reason=_failure_reason(outcome, question, result),
        trace=trace_path.name, text_rejections=result.text_rejections, outcome=outcome,
        # Only an accepted call sets the status, so a rejected call's category is never recorded.
        reason_category=result.answer["reason_category"] if result.status == CANNOT_ANSWER else "",
        model_retries=result.model_retries, retry_wait_seconds=result.retry_wait_seconds)


def _failure_reason(outcome: str, question: dict, result: RunResult) -> str:
    """Why a run did not pass, in the words compare groups failures by (R-010)."""
    if outcome in PASSING:
        return ""
    if outcome == "declined_wrongly":
        return "declined an answerable question"
    if outcome == "wrong_number":
        return "answered an unanswerable question" if _unanswerable(question) else "wrong number"
    # The fallback is the one a run without a reason had before outcomes; the loop gives every failed run one.
    return result.reason or "wrong number"


def _print_row(row: RunRow, repeats: int) -> None:
    note = row.trace if row.passed else f"{row.failure_reason} ({row.trace})"
    # A null expected is never formatted as a number (security F-4). The category is one of a fixed list,
    # checked by the loop before the run could finish with it, so it is safe to print.
    expected = "can't tell" if row.expected is None else f"{row.expected:,.2f}"
    got = f"can't tell ({row.reason_category})" if row.reason_category else row.headline_value
    print(f"{'PASS' if row.passed else 'FAIL'}  {row.question_id:<22} repeat {row.repeat}/{repeats}  "
          f"{row.outcome:<16}  expected {expected}  got {got}  steps {row.steps}  calls {row.tool_calls}  "
          f"warnings {row.warnings}  {note}")


def _print_totals(config: Config, rows: list) -> None:
    passed = sum(row.passed for row in rows)
    print(f"{config.model.name} ({config.model.model}): {passed}/{len(rows)} passed")
    counts = ", ".join(f"{outcome} {sum(row.outcome == outcome for row in rows)}" for outcome in OUTCOMES)
    print(f"Outcomes: {counts}")


def _run_all(ask: Callable[..., tuple], questions: list, expected: list, repeat: int) -> list:
    rows = []
    for question, value in zip(questions, expected):
        for number in range(1, repeat + 1):
            # A failed run comes back as a failed row; only a bug raises, and that leaves the scorecard incomplete.
            row = grade_one(ask, question, value, number)
            _print_row(row, repeat)
            rows.append(row)
    return rows


# limit: six parameters; the design adds as_of to run_evals' existing four (D-4, technical-design.md Backend table),
# and pydantic-agent adds the version to run, keyword-only so no caller passes it by position (its design D-3).
def run_evals(config: Config, path: Path, only: str = "", repeat: int = 1, as_of: date | None = None, *,
              version: AgentVersion = HARNESS) -> list:
    """Run each selected question `repeat` times with `version`, each as of its own date, and write the scorecard.

    Returns the rows.
    """
    # Before the lake lookup and the claim: a bad mark would decide which finish passes (D-13). Every question
    # in the file, not only the one --only selects, so a bad mark does not wait for a full run (review F-1).
    check_questions(load_questions(path))
    questions = select_questions(path, only)
    questions, ignored = with_as_of(questions, as_of)
    if ignored:
        print(f"--as-of {as_of.isoformat()} ignored: every question has its own as_of.")
    # Everything that can fail without a model happens before the claim, so a bad setup leaves no file (A4, A5).
    files = lake_files(config, questions)
    questions = [{**question, "as_of": files[question["id"]][1]} for question in questions]
    expected = [None if _unanswerable(question) else expected_value(config, question) for question in questions]
    setup = setup_record(config, [question["id"] for question in questions], repeat,
                         {question["id"]: question["as_of"].isoformat() for question in questions})
    # Set here, not in setup_record, whose keys tests/test_scorecard.py pins. A scorecard without the key is
    # from the first version (pydantic-agent design D-4).
    setup["agent"] = version.name
    scorecard = scorecard_path(config.root / "evals" / "results", config.model, datetime.now())
    claim(scorecard, setup)
    # --repeat has no upper bound, so the size and target of the run are stated before it starts costing (A3).
    print(f"{len(questions) * repeat} runs ({len(questions)} questions x {repeat}) "
          f"with {config.model.name} ({config.model.model})")
    rows = _run_all(partial(version.ask, config), questions, expected, repeat)
    finish(scorecard, setup, rows)
    print(f"\nScorecard: {scorecard}")
    _print_totals(config, rows)
    return rows
