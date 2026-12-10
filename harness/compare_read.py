"""Read one scorecard file for comparing: load it, refuse what is not a usable scorecard, clean what gets printed.

Kept apart from harness.compare so each file holds one step and stays well under the size limit
(.sdlc/compare/technical-design.md, amendment A4).
"""

import json
import math
from pathlib import Path

# Each compared figure: its key in a scorecard summary and the decimals it prints with.
# Token averages print as whole numbers (plan decision P-5).
FIGURES = {"steps": ("avg_steps", 1), "input_tokens": ("avg_input_tokens", 0),
           "output_tokens": ("avg_output_tokens", 0), "seconds": ("avg_seconds", 1)}
# The only scorecard format this version reads (Q6).
SCHEMA_VERSION = 1
# A hand-edited scorecard can hold any JSON type where the writer puts one; each is named as a refusal reads it.
KINDS = {"text": str, "a number": (int, float), "an object": dict, "true or false": bool}
# What each run row must hold. An expected value is only compared and printed, so it may be of any type.
RUN_FIELDS = {"question_id": "text", "expected": None, "passed": "true or false", "failure_reason": "text"}
# Longest printed text: a failure reason can hold 300 characters of a model server's words (D4);
# any other value from a file is a name, an id or a number, so 60 keeps a refusal on one line.
REASON_WIDTH, VALUE_WIDTH = 120, 60


class CompareError(ValueError):
    """A file or a pair of scorecards that cannot be compared fairly."""


def clean(value, limit: int = VALUE_WIDTH) -> str:
    """A value from a scorecard file as text that is safe to print, at most limit characters long (D4, SC-001)."""
    # A file from elsewhere can carry terminal escape sequences, which rewrite what the terminal shows.
    text = "".join(character if character.isprintable() else "?" for character in str(value))
    if len(text) <= limit:
        return text
    return text[:limit - 1] + "…"


def read_scorecard(path) -> dict:
    """The scorecard at path, with the path as it was typed under 'file'. Raises CompareError when it cannot be used."""
    file = str(path)
    card = _load(file)
    # Version, then status, then fields: an unfinished scorecard has no runs or summary, and "not complete"
    # says what happened where "is missing 'runs'" would not (plan decision P-2).
    _check_version(card, file)
    _check_status(card, file)
    _check_fields(card, file)
    return {**card, "file": file}


def _load(file: str) -> dict:
    # Each message gives the file's name and a reason, never its text: a wrong file may hold a key (SC-002).
    try:
        card = json.loads(Path(file).read_text(encoding="utf-8"), parse_constant=_finite, parse_float=_finite,
                          parse_int=lambda digits: _finite(digits, int))
    except FileNotFoundError as error:
        raise CompareError(f"{file}: not found") from error
    except OSError as error:
        # A folder, or a file that may not be read: one line, like any other file that is no scorecard (P-7).
        raise CompareError(f"{file}: is not a scorecard (cannot be read)") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CompareError(f"{file}: is not a scorecard (not valid JSON)") from error
    except (ValueError, RecursionError, OverflowError) as error:
        # A hand-made file can hold numbers and nesting that no scorecard writer produces (review finding 4).
        raise CompareError(f"{file}: is not a scorecard (a number is not finite or too large, "
                           "or the nesting is too deep)") from error
    if not isinstance(card, dict):
        raise CompareError(f"{file}: is not a scorecard (not a JSON object)")
    return card


def _finite(text: str, kind=float):
    """A number from the file as kind; NaN, Infinity and one too large for a float are refused (finding 4)."""
    if not math.isfinite(float(text)):
        raise ValueError("not a finite number")
    return kind(text)


def _check_version(card: dict, file: str) -> None:
    version = _require(card, "schema_version", "schema_version", file)
    if version != SCHEMA_VERSION:
        raise CompareError(f"{file}: schema_version {clean(version)} is not supported (this version reads {SCHEMA_VERSION})")


def _check_status(card: dict, file: str) -> None:
    status = _require(card, "status", "status", file)
    if status != "complete":
        raise CompareError(f"{file}: is not complete (status: {clean(status)}); an eval that stopped early cannot be compared")


def _check_fields(card: dict, file: str) -> None:
    """Refuse a scorecard that lacks a field the comparison reads, or holds another type there,
    so compare and render never meet a KeyError or a TypeError."""
    question_ids = _check_setup(_require(card, "setup", "setup", file), file)
    for index, row in enumerate(_require_list(card, "runs", "runs", file)):
        for key, kind in RUN_FIELDS.items():
            _typed(_require(row, key, f"runs[{index}].{key}", file), kind, f"runs[{index}].{key}", file)
    summary = _require(card, "summary", "summary", file)
    _check_tally(_require(summary, "overall", "summary.overall", file), "summary.overall", file)
    per_question = _require(summary, "per_question", "summary.per_question", file)
    with_runs = {row["question_id"] for row in card["runs"]}
    for question_id in question_ids:
        name = f"summary.per_question.{clean(question_id)}"
        _check_tally(_require(per_question, question_id, name, file), name, file)
        if question_id not in with_runs:
            raise CompareError(f"{file}: question '{clean(question_id)}' has no runs")
    name = "summary.failure_reasons"
    for reason, count in _typed(_require(summary, "failure_reasons", name, file), "an object", name, file).items():
        _typed(count, "a number", f"{name}.{clean(reason)}", file)


def _check_setup(setup, file: str) -> list:
    """The question ids, once every setup field the comparison reads is there and of the right type."""
    for key in ("name", "model"):
        _require(_require(setup, "profile", "setup.profile", file), key, f"setup.profile.{key}", file)
    _typed(_require(setup, "repeat", "setup.repeat", file), "a number", "setup.repeat", file)
    _require(setup, "graded_on", "setup.graded_on", file)
    # Limits and code only feed the notices, so a scorecard without them is still compared (R-007);
    # as_of is missing from scorecards older than the metric layer (D-8).
    for key in ("limits", "code", "as_of"):
        _typed(setup.get(key, {}), "an object", f"setup.{key}", file)
    if setup.get("code", {}).get("commit") is not None:
        _typed(setup["code"]["commit"], "text", "setup.code.commit", file)
    question_ids = _require_list(setup, "question_ids", "setup.question_ids", file)
    for index, question_id in enumerate(question_ids):
        _typed(question_id, "text", f"setup.question_ids[{index}]", file)
    if len(set(question_ids)) != len(question_ids):
        raise CompareError(f"{file}: 'setup.question_ids' lists a question more than once")
    return question_ids


def _check_tally(tally, name: str, file: str) -> None:
    for key in ("passed", "total"):
        _typed(_require(tally, key, f"{name}.{key}", file), "a number", f"{name}.{key}", file)
    for key, _ in FIGURES.values():
        # A null average is the writer's own value for "no run reported usage" (R-004).
        average = _require(tally, key, f"{name}.{key}", file)
        if average is not None and _typed(average, "a number", f"{name}.{key}", file) < 0:
            raise CompareError(f"{file}: '{name}.{key}' is below 0")
    # The change in points divides by each total.
    if tally["total"] == 0:
        raise CompareError(f"{file}: has no runs ('{name}.total' is 0)")
    passed, total = tally["passed"], tally["total"]
    if not (isinstance(passed, int) and isinstance(total, int) and 0 <= passed <= total):
        raise CompareError(f"{file}: '{name}' needs whole numbers with 0 <= passed <= total")


def _typed(value, kind, name: str, file: str):
    """value, or a refusal that names the field when it is not of this kind. No kind accepts any value."""
    # True is an int to Python, and it is not a count or an average.
    wrong_bool = isinstance(value, bool) and kind != "true or false"
    if kind and (wrong_bool or not isinstance(value, KINDS[kind])):
        raise CompareError(f"{file}: '{name}' is not {kind}")
    return value


def _require(holder, key: str, name: str, file: str):
    """holder[key], or a refusal that names the field."""
    if not isinstance(holder, dict) or key not in holder:
        raise CompareError(f"{file}: is missing '{name}'")
    return holder[key]


def _require_list(holder, key: str, name: str, file: str) -> list:
    value = _require(holder, key, name, file)
    if not isinstance(value, list):
        raise CompareError(f"{file}: is missing '{name}'")
    return value
