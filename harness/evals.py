"""Golden-question evals: run each question, grade the headline number, write the scorecard.

Grading the number alone is deliberately strict and cheap. The trace of each run
holds the rest (every turn and tool call) for comparing models.
"""

import tomllib
from datetime import datetime
from pathlib import Path

from harness.app import ask
from harness.catalog import METRICS
from harness.config import Config
from harness.loop import RunResult
from harness.scorecard import RunRow, claim, finish, scorecard_path, setup_record
from harness.sql_runner import connect


def load_questions(path: Path) -> list:
    return tomllib.loads(path.read_text())["question"]


def select_questions(path: Path, only: str) -> list:
    questions = [question for question in load_questions(path) if not only or question["id"] == only]
    if not questions:
        wanted = f"with id '{only}' " if only else ""
        raise ValueError(f"No question {wanted}in {path}; nothing was run.")
    return questions


def expected_value(config: Config, question: dict) -> float:
    sql = question["expected_sql"].format(**{name: metric["sql"] for name, metric in METRICS.items()})
    con = connect(config.warehouse_path)
    try:
        return float(con.execute(sql).fetchone()[0])
    finally:
        con.close()


def is_match(expected: float, got: float, question: dict) -> bool:
    if question.get("compare") == "abs":
        expected, got = abs(expected), abs(got)
    return abs(expected - got) <= question["tolerance"] * max(abs(expected), 1e-9)


def grade_one(config: Config, question: dict, expected: float, repeat: int) -> RunRow:
    # The id is in the label because the trace's own slug is cut short, so two long questions could share it (R-012).
    label = f"{question['id']}-r{repeat}"
    result, trace_path = ask(config, question["question"], echo=False, trace_label=label)
    got = result.answer.get("headline_value") if result.status == "answered" else None
    passed = got is not None and is_match(expected, float(got), question)
    return RunRow(
        question_id=question["id"], repeat=repeat, passed=passed, expected=expected, headline_value=got,
        steps=result.steps, tool_calls=result.tool_calls, warnings=len(result.warnings),
        rejected_answers=result.rejected_answers, tool_errors=result.tool_errors,
        recovered_tool_calls=result.recovered_tool_calls,
        input_tokens=result.usage.get("input_tokens"), output_tokens=result.usage.get("output_tokens"),
        seconds=round(result.seconds, 3), failure_reason=_failure_reason(result, passed),
        trace=trace_path.name, text_rejections=result.text_rejections,
        model_retries=result.model_retries, retry_wait_seconds=result.retry_wait_seconds)


def _failure_reason(result: RunResult, passed: bool) -> str:
    if passed:
        return ""
    return result.reason or "wrong number"


def _print_row(row: RunRow, repeats: int) -> None:
    note = row.trace if row.passed else f"{row.failure_reason} ({row.trace})"
    print(f"{'PASS' if row.passed else 'FAIL'}  {row.question_id:<22} repeat {row.repeat}/{repeats}  "
          f"expected {row.expected:,.2f}  got {row.headline_value}  steps {row.steps}  calls {row.tool_calls}  "
          f"warnings {row.warnings}  {note}")


def _run_all(config: Config, questions: list, expected: list, repeat: int) -> list:
    rows = []
    for question, value in zip(questions, expected):
        for number in range(1, repeat + 1):
            # A failed run comes back as a failed row; only a bug raises, and that leaves the scorecard incomplete.
            row = grade_one(config, question, value, number)
            _print_row(row, repeat)
            rows.append(row)
    return rows


def run_evals(config: Config, path: Path, only: str = "", repeat: int = 1) -> list:
    """Run each selected question `repeat` times and write the scorecard. Returns the rows."""
    questions = select_questions(path, only)
    # Everything that can fail without a model happens before the claim, so a bad setup leaves no file (A4, A5).
    expected = [expected_value(config, question) for question in questions]
    setup = setup_record(config, [question["id"] for question in questions], repeat)
    scorecard = scorecard_path(config.root / "evals" / "results", config.model, datetime.now())
    claim(scorecard, setup)
    # --repeat has no upper bound, so the size and target of the run are stated before it starts costing (A3).
    print(f"{len(questions) * repeat} runs ({len(questions)} questions x {repeat}) "
          f"with {config.model.name} ({config.model.model})")
    rows = _run_all(config, questions, expected, repeat)
    finish(scorecard, setup, rows)
    print(f"\nScorecard: {scorecard}")
    passed = sum(row.passed for row in rows)
    print(f"{config.model.name} ({config.model.model}): {passed}/{len(rows)} passed")
    return rows
