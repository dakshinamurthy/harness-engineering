"""The comparison worked out by harness.compare, as plain text: one helper per printed block.

Kept apart from reading, checking and comparing so each file stays within the size limit
(.sdlc/compare/technical-design.md, D1 and D6).
"""

from harness.compare import FIGURES, REASON_WIDTH, clean

COLUMNS = ["question", "passed old", "new", "change", "steps old", "new", "diff", "in-tokens old", "new", "diff",
           "out-tokens old", "new", "diff", "seconds old", "new", "diff"]
# Fixed wording: the samples are a few runs per question, so the text never judges a difference (R-003).
CAUTION = "Differences this small can come from run-to-run variation alone."
# A commit prints in git's short form.
COMMIT_WIDTH = 7


def render(comparison: dict) -> str:
    """The comparison as plain text: the two files, setup notices, the table, failure reasons, the caution line last.

    Every string that came from a scorecard file goes through clean() on its way in (D4).
    """
    return "\n".join([*_header(comparison), *_notices(comparison["notices"]), "", *_table(comparison), "",
                      *_failure_reasons(comparison["failure_reasons"]), "", _caution(comparison)])


def _header(comparison: dict) -> list:
    width = max(len(comparison[side]["file"]) for side in ("old", "new"))
    lines = ["Comparing"]
    for name in ("old", "new"):
        side = comparison[name]
        setup = f"{clean(side['profile'])} / {clean(side['model'])}   {_runs(side['repeat'])}"
        # The file is the path as it was typed, not text from a scorecard, so it is printed whole.
        lines.append(f"  {name}: {side['file']:<{width}}   {setup}")
    return lines


def _notices(notices: list) -> list:
    if not notices:
        return ["Notices", "  setups match"]
    return ["Notices", *[f"  {_notice(notice)}" for notice in notices]]


def _notice(notice: dict) -> str:
    if notice["kind"] == "dirty":
        return f"{notice['side']} was run with uncommitted changes (dirty)"
    if notice["kind"] == "unknown_commit":
        return f"{notice['side']} has no code commit recorded (version unknown)"
    name = clean(notice["field"].replace(".", " "))
    return f"{name} differs: {_setting(notice, 'old')} → {_setting(notice, 'new')}"


def _setting(notice: dict, side: str) -> str:
    value = notice[side]
    if value == "":
        return "(empty)"
    if notice["field"] == "code.commit":
        return clean(value[:COMMIT_WIDTH])
    return clean(value)


def _table(comparison: dict) -> list:
    rows = [COLUMNS] + [_cells(line) for line in [*comparison["questions"], comparison["overall"]]]
    widths = [max(len(row[column]) for row in rows) for column in range(len(COLUMNS))]
    return [_table_line(row, widths) for row in rows]


def _table_line(row: list, widths: list) -> str:
    numbers = [cell.rjust(width) for cell, width in zip(row[1:], widths[1:])]
    return "  ".join([row[0].ljust(widths[0]), *numbers])


def _cells(line: dict) -> list:
    passed = line["passed"]
    cells = [clean(line["question"]), _count(passed["old"]), _count(passed["new"]), _signed(passed["change"], 1) + " pt"]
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


def _failure_reasons(reasons: dict) -> list:
    groups = [("overall", reasons["overall"]),
              *[(clean(question["question"]), question["reasons"]) for question in reasons["questions"]]]
    # The label is printed once, beside the first reason of its group.
    rows = [[label if index == 0 else "", clean(count["reason"], REASON_WIDTH), str(count["old"]), str(count["new"])]
            for label, counts in groups for index, count in enumerate(counts)]
    if not rows:
        return ["Failure reasons", "  none on either side"]
    rows.insert(0, ["", "", "old", "new"])
    widths = [max(len(row[column]) for row in rows) for column in range(4)]
    lines = [f"  {row[0]:<{widths[0]}}  {row[1]:<{widths[1]}}  {row[2]:>{widths[2]}}  {row[3]:>{widths[3]}}"
             for row in rows]
    # The heading shares its line with the two count columns.
    lines[0] = "Failure reasons" + lines[0][len("Failure reasons"):]
    return lines


def _caution(comparison: dict) -> str:
    old, new = comparison["old"]["repeat"], comparison["new"]["repeat"]
    if old == new:
        return f"{_runs(old)} on each side. {CAUTION}"
    return f"{_runs(old)} in old, {new} in new. {CAUTION}"


def _runs(repeat: int) -> str:
    return f"{repeat} run{'' if repeat == 1 else 's'} per question"
