"""Compare two scorecards: this module reads, checks and compares them; harness.compare_text prints the result.

The steps are separate functions so tests assert on numbers, not on column spacing
(.sdlc/compare/technical-design.md, D1 and amendment A1).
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
TOKEN_FIGURES = ("input_tokens", "output_tokens")  # Also a run row's keys: null when the run reported no usage (A3).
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
    # Limits and code only feed the notices, so a scorecard without them is still compared (R-007).
    for key in ("limits", "code"):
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


def check_comparable(old: dict, new: dict) -> None:
    """Raise CompareError when the two scorecards cannot be compared fairly (R-005 d, e, f)."""
    _check_same_questions(old["setup"]["question_ids"], new["setup"]["question_ids"])
    old_graded, new_graded = old["setup"]["graded_on"], new["setup"]["graded_on"]
    if old_graded != new_graded:
        raise CompareError(f"the two scorecards were graded differently (graded_on: {clean(old_graded)} vs {clean(new_graded)})")
    old_expected, new_expected = _expected(old), _expected(new)
    for question_id in old["setup"]["question_ids"]:
        # A changed expected value is the only grading change a scorecard can show (P-3).
        if not _same_expected(old_expected[question_id], new_expected[question_id]):
            values = f"{clean(old_expected[question_id])} vs {clean(new_expected[question_id])}"
            raise CompareError(f"question '{clean(question_id)}' has a different expected value in each scorecard "
                               f"({values})")


def _same_expected(old, new) -> bool:
    # An expected number is stored unrounded, so its last bits follow the order the database summed in (A2).
    # The tolerance is far below any grading tolerance; anything that is not a number must be equal.
    numbers = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (old, new))
    return math.isclose(old, new, rel_tol=1e-9) if numbers else old == new


def _check_same_questions(old_ids: list, new_ids: list) -> None:
    # As sets: the same questions in another order are the same eval (Q5).
    sides = [("only in old", [question_id for question_id in old_ids if question_id not in new_ids]),
             ("only in new", [question_id for question_id in new_ids if question_id not in old_ids])]
    found = [f"{label}: {', '.join(clean(question_id) for question_id in ids)}" for label, ids in sides if ids]
    if found:
        raise CompareError(f"the two scorecards cover different questions: {'; '.join(found)}")


def _expected(card: dict) -> dict:
    """Each question's expected value, from its first run (P-3)."""
    return {row["question_id"]: row["expected"] for row in reversed(card["runs"])}


def compare(old: dict, new: dict) -> dict:
    """What changed from old to new, as plain data. Every change and difference is new minus old (R-001)."""
    # The figures are each scorecard's own summary, not recomputed from its runs (D3).
    old_summary, new_summary = old["summary"], new["summary"]
    questions = [_line(question_id, old_summary["per_question"][question_id], new_summary["per_question"][question_id])
                 for question_id in old["setup"]["question_ids"]]
    lines = [*questions, _line("overall", old_summary["overall"], new_summary["overall"])]
    for line, question_id in zip(lines, [*old["setup"]["question_ids"], None]):
        line["usage_runs"] = {"old": _usage_runs(old, question_id), "new": _usage_runs(new, question_id)}
    return {"old": _side(old), "new": _side(new), "notices": _notices(old["setup"], new["setup"]),
            "questions": questions, "overall": lines[-1], "failure_reasons": _failure_reasons(old, new)}


def _usage_runs(card: dict, question_id) -> dict:
    """How many runs reported each token figure, for one question or (None) for all: an average covers these (A3)."""
    rows = [row for row in card["runs"] if question_id in (None, row["question_id"])]
    return {figure: sum(row.get(figure) is not None for row in rows) for figure in TOKEN_FIGURES}


def _side(card: dict) -> dict:
    setup = card["setup"]
    return {"file": card["file"], "profile": setup["profile"]["name"], "model": setup["profile"]["model"],
            "repeat": setup["repeat"]}


def _line(label: str, old: dict, new: dict) -> dict:
    line = {"question": label, "passed": _passes(old, new)}
    for figure, (key, _) in FIGURES.items():
        line[figure] = _difference(old[key], new[key])
    return line


def _passes(old: dict, new: dict) -> dict:
    # From the counts: the stored pass_rate is rounded to 3 places, so 2/3 against 1/3 would give -33.4 (P-5).
    change = 100 * (new["passed"] / new["total"] - old["passed"] / old["total"])
    return {"old": (old["passed"], old["total"]), "new": (new["passed"], new["total"]), "change": round(change, 1)}


def _difference(old, new) -> dict:
    # A null average means no run reported usage; subtracting it as 0 would invent a difference (R-004).
    # This is the difference of the stored averages; the text prints that of the two printed values (finding 2).
    return {"old": old, "new": new, "diff": None if None in (old, new) else round(new - old, 3)}


def _notices(old: dict, new: dict) -> list:
    """Each difference between the two setups; none of them stops the comparison (R-007, P-1)."""
    notices = [*_differing("profile", old["profile"], new["profile"]),
               *_differing("limits", old.get("limits", {}), new.get("limits", {})),
               *_differing("repeat", {"repeat": old["repeat"]}, {"repeat": new["repeat"]})]
    old_code, new_code = old.get("code", {}), new.get("code", {})
    # An unknown commit cannot be said to differ from anything; it gets its own notice below.
    if None not in (old_code.get("commit"), new_code.get("commit")):
        notices += _differing("code", {"commit": old_code["commit"]}, {"commit": new_code["commit"]})
    for side, code in (("old", old_code), ("new", new_code)):
        if code.get("commit") is None:
            notices.append({"kind": "unknown_commit", "side": side})
        # With uncommitted edits the commit does not fully identify the code that ran.
        if code.get("dirty") is True:
            notices.append({"kind": "dirty", "side": side})
    return notices


def _differing(group: str, old: dict, new: dict) -> list:
    """One notice per key whose value differs, named 'group.key' ('repeat' stands alone)."""
    keys = [key for key in dict.fromkeys([*old, *new]) if old.get(key) != new.get(key)]
    return [{"kind": "differs", "field": key if key == group else f"{group}.{key}", "old": old.get(key),
             "new": new.get(key)} for key in keys]


def _failure_reasons(old: dict, new: dict) -> dict:
    """How often each failure reason occurred on each side, overall and under each question with a failed run."""
    # Overall is the scorecard's own count; a summary has no per-question reasons, so those come from the runs (D3).
    old_runs, new_runs = _reasons_by_question(old), _reasons_by_question(new)
    questions = [{"question": question_id, "reasons": _counts(old_runs.get(question_id, {}),
                                                              new_runs.get(question_id, {}))}
                 for question_id in old["setup"]["question_ids"] if question_id in old_runs or question_id in new_runs]
    return {"overall": _counts(old["summary"]["failure_reasons"], new["summary"]["failure_reasons"]),
            "questions": questions}


def _counts(old: dict, new: dict) -> list:
    # Keyed by the full text, as the scorecard counts them: two reasons that differ late stay two (R-008).
    return [{"reason": reason, "old": old.get(reason, 0), "new": new.get(reason, 0)}
            for reason in dict.fromkeys([*old, *new])]


def _reasons_by_question(card: dict) -> dict:
    by_question = {}
    for row in card["runs"]:
        if not row["passed"]:
            counts = by_question.setdefault(row["question_id"], {})
            counts[row["failure_reason"]] = counts.get(row["failure_reason"], 0) + 1
    return by_question
