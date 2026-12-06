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
CAUTION = "Differences this small can come from run-to-run variation alone."


class CompareError(ValueError):
    """A file or a pair of scorecards that cannot be compared fairly."""


def read_scorecard(path) -> dict:
    """The scorecard at path, with the path as it was typed under 'file'."""
    card = json.loads(Path(path).read_text())
    return {**card, "file": str(path)}


def check_comparable(old: dict, new: dict) -> None:
    """Raise CompareError when the two scorecards cannot be compared fairly. No pair is refused yet."""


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
