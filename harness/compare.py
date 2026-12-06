"""Compare two scorecards: read both, check the pair is fair to compare, work out what changed, render it as text.

The steps are separate functions so tests assert on numbers, not on column spacing
(.sdlc/compare/technical-design.md, D1).
"""

import json
from pathlib import Path

# Each compared figure: its key in a scorecard summary and the decimals it prints with.
# Token averages print as whole numbers (plan decision P-5).
FIGURES = {"steps": ("avg_steps", 1), "input_tokens": ("avg_input_tokens", 0),
           "output_tokens": ("avg_output_tokens", 0), "seconds": ("avg_seconds", 1)}
COLUMNS = ["question", "passed old", "new", "change", "steps old", "new", "diff", "in-tokens old", "new", "diff",
           "out-tokens old", "new", "diff", "seconds old", "new", "diff"]
# Fixed wording: the samples are a few runs per question, so the text never judges a difference (R-003).
# The only scorecard format this version reads (Q6).
SCHEMA_VERSION = 1
CAUTION = "Differences this small can come from run-to-run variation alone."


class CompareError(ValueError):
    """A file or a pair of scorecards that cannot be compared fairly."""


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
        card = json.loads(Path(file).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise CompareError(f"{file}: not found") from error
    except OSError as error:
        # A folder, or a file that may not be read: one line, like any other file that is no scorecard (P-7).
        raise CompareError(f"{file}: is not a scorecard (cannot be read)") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CompareError(f"{file}: is not a scorecard (not valid JSON)") from error
    if not isinstance(card, dict):
        raise CompareError(f"{file}: is not a scorecard (not a JSON object)")
    return card


def _check_version(card: dict, file: str) -> None:
    version = _require(card, "schema_version", "schema_version", file)
    if version != SCHEMA_VERSION:
        raise CompareError(f"{file}: schema_version {version} is not supported (this version reads {SCHEMA_VERSION})")


def _check_status(card: dict, file: str) -> None:
    status = _require(card, "status", "status", file)
    if status != "complete":
        raise CompareError(f"{file}: is not complete (status: {status}); an eval that stopped early cannot be compared")


def _check_fields(card: dict, file: str) -> None:
    """Refuse a scorecard that lacks a field the comparison reads, so compare and render never meet a KeyError."""
    setup = _require(card, "setup", "setup", file)
    for key in ("name", "model"):
        _require(_require(setup, "profile", "setup.profile", file), key, f"setup.profile.{key}", file)
    for key in ("repeat", "graded_on"):
        _require(setup, key, f"setup.{key}", file)
    question_ids = _require_list(setup, "question_ids", "setup.question_ids", file)
    for index, row in enumerate(_require_list(card, "runs", "runs", file)):
        for key in ("question_id", "expected"):
            _require(row, key, f"runs[{index}].{key}", file)
    summary = _require(card, "summary", "summary", file)
    _check_tally(_require(summary, "overall", "summary.overall", file), "summary.overall", file)
    per_question = _require(summary, "per_question", "summary.per_question", file)
    for question_id in question_ids:
        name = f"summary.per_question.{question_id}"
        _check_tally(_require(per_question, question_id, name, file), name, file)


def _check_tally(tally, name: str, file: str) -> None:
    for key in ("passed", "total", *[key for key, _ in FIGURES.values()]):
        _require(tally, key, f"{name}.{key}", file)
    # The change in points divides by each total.
    if tally["total"] == 0:
        raise CompareError(f"{file}: has no runs ('{name}.total' is 0)")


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
        raise CompareError(f"the two scorecards were graded differently (graded_on: {old_graded} vs {new_graded})")
    old_expected, new_expected = _expected(old), _expected(new)
    for question_id in old["setup"]["question_ids"]:
        # Exact equality: a changed expected value is the only grading change a scorecard can show (P-3).
        if old_expected.get(question_id) != new_expected.get(question_id):
            raise CompareError(f"question '{question_id}' has a different expected value in each scorecard "
                               f"({old_expected.get(question_id)} vs {new_expected.get(question_id)})")


def _check_same_questions(old_ids: list, new_ids: list) -> None:
    # As sets: the same questions in another order are the same eval (Q5).
    sides = [("only in old", [question_id for question_id in old_ids if question_id not in new_ids]),
             ("only in new", [question_id for question_id in new_ids if question_id not in old_ids])]
    found = [f"{label}: {', '.join(ids)}" for label, ids in sides if ids]
    if found:
        raise CompareError(f"the two scorecards cover different questions: {'; '.join(found)}")


def _expected(card: dict) -> dict:
    """Each question's expected value, from its first run (P-3)."""
    expected = {}
    for row in card["runs"]:
        expected.setdefault(row["question_id"], row["expected"])
    return expected


def compare(old: dict, new: dict) -> dict:
    """What changed from old to new, as plain data. Every change and difference is new minus old (R-001)."""
    # The figures are each scorecard's own summary, not recomputed from its runs (D3).
    old_summary, new_summary = old["summary"], new["summary"]
    questions = [_line(question_id, old_summary["per_question"][question_id], new_summary["per_question"][question_id])
                 for question_id in old["setup"]["question_ids"]]
    return {"old": _side(old), "new": _side(new), "questions": questions,
            "overall": _line("overall", old_summary["overall"], new_summary["overall"])}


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
    if old is None or new is None:
        return {"old": old, "new": new, "diff": None}
    return {"old": old, "new": new, "diff": round(new - old, 3)}


def render(comparison: dict) -> str:
    """The comparison as plain text: the two files, the table, and the caution line last."""
    return "\n".join([*_header(comparison), "", *_table(comparison), "", _caution(comparison)])


def _header(comparison: dict) -> list:
    width = max(len(comparison[side]["file"]) for side in ("old", "new"))
    lines = ["Comparing"]
    for name in ("old", "new"):
        side = comparison[name]
        lines.append(f"  {name}: {side['file']:<{width}}   {side['profile']} / {side['model']}   {_runs(side['repeat'])}")
    return lines


def _table(comparison: dict) -> list:
    rows = [COLUMNS] + [_cells(line) for line in [*comparison["questions"], comparison["overall"]]]
    widths = [max(len(row[column]) for row in rows) for column in range(len(COLUMNS))]
    return [_table_line(row, widths) for row in rows]


def _table_line(row: list, widths: list) -> str:
    numbers = [cell.rjust(width) for cell, width in zip(row[1:], widths[1:])]
    return "  ".join([row[0].ljust(widths[0]), *numbers])


def _cells(line: dict) -> list:
    passed = line["passed"]
    cells = [line["question"], _count(passed["old"]), _count(passed["new"]), _signed(passed["change"], 1) + " pt"]
    for figure, (_, decimals) in FIGURES.items():
        values = line[figure]
        cells += [_number(values["old"], decimals), _number(values["new"], decimals),
                  _signed(values["diff"], decimals)]
    return cells


def _count(passes: tuple) -> str:
    return f"{passes[0]}/{passes[1]}"


def _number(value, decimals: int) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.{decimals}f}"


def _signed(value, decimals: int) -> str:
    if value is None:
        return "n/a"
    # No sign on a zero, including a small difference that rounds to it: "-0.0" would read as a change.
    if round(value, decimals) == 0:
        return _number(0, decimals)
    return f"{value:+,.{decimals}f}"


def _caution(comparison: dict) -> str:
    old, new = comparison["old"]["repeat"], comparison["new"]["repeat"]
    if old == new:
        return f"{_runs(old)} on each side. {CAUTION}"
    return f"{_runs(old)} in old, {new} in new. {CAUTION}"


def _runs(repeat: int) -> str:
    return f"{repeat} run{'' if repeat == 1 else 's'} per question"
