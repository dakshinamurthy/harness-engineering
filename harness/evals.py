"""Golden-question evals: run each question, grade the headline number, report.

Grading the number alone is deliberately strict and cheap. The trace of each run
holds the rest (steps, warnings, rejected answers) for comparing models.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from harness.app import ask
from harness.catalog import METRICS
from harness.config import Config
from harness.sql_runner import connect


@dataclass
class Grade:
    id: str
    passed: bool
    expected: float
    got: object
    steps: int
    tool_calls: int
    warnings: int
    note: str


def load_questions(path: Path) -> list:
    return tomllib.loads(path.read_text())["question"]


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


def grade_one(config: Config, question: dict) -> Grade:
    expected = expected_value(config, question)
    result, trace_path = ask(config, question["question"], echo=False)
    got = result.answer.get("headline_value") if result.status == "answered" else None
    passed = got is not None and is_match(expected, float(got), question)
    note = trace_path.name if passed else (result.reason or "wrong number") + f" ({trace_path.name})"
    return Grade(question["id"], passed, expected, got, result.steps, result.tool_calls,
                 len(result.warnings), note)


def run_evals(config: Config, path: Path, only: str = "") -> list:
    grades = []
    for question in load_questions(path):
        if only and question["id"] != only:
            continue
        grade = grade_one(config, question)
        print(f"{'PASS' if grade.passed else 'FAIL'}  {grade.id:<22} expected {grade.expected:,.2f}  "
              f"got {grade.got}  steps {grade.steps}  calls {grade.tool_calls}  "
              f"warnings {grade.warnings}  {grade.note}")
        grades.append(grade)
    passed = sum(grade.passed for grade in grades)
    print(f"\n{config.model.name} ({config.model.model}): {passed}/{len(grades)} passed")
    return grades
