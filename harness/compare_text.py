"""The comparison worked out by harness.compare, as plain text: one helper per printed block.

Kept apart from reading, checking and comparing so each file stays within the size limit
(.sdlc/compare/technical-design.md, amendment A1 to D1, and D6).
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
                      *_failure_reasons(comparison), "", _caution(comparison)])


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
        old, new = line[figure]["old"], line[figure]["new"]
        cells += [_number(old, decimals) + _coverage(line, figure, "old"),
                  _number(new, decimals) + _coverage(line, figure, "new"),
                  _signed(_printed_diff(old, new, decimals), decimals)]
    return cells


def _printed_diff(old, new, decimals: int):
    """The difference of the two averages as they are printed, so a row always adds up to the eye (review finding 2).

    Worked out here, not in compare: its 'diff' stays the true difference of the stored averages, and with each side
    rounded on its own that one can print as 1.1  1.1  +0.1.
    """
    if old is None or new is None:
        return None
    return round(new, decimals) - round(old, decimals)


def _coverage(line: dict, figure: str, side: str) -> str:
    """' (1/3)' beside a token average that covers only some of that side's runs for the line (amendment A3)."""
    reported, runs = line["usage_runs"][side].get(figure), line["passed"][side][1]
    # No count beside n/a (no run reported usage), nor when every run did: the average then means what it says.
    if line[figure][side] is None or reported is None or reported >= runs:
        return ""
    return f" ({reported}/{runs})"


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


def _failure_reasons(comparison: dict) -> list:
    reasons = comparison["failure_reasons"]
    groups = [("overall", reasons["overall"]),
              *[(clean(question["question"]), question["reasons"]) for question in reasons["questions"]]]
    # The label is printed once, beside the first reason of its group.
    rows = [[label if index == 0 else "", clean(count["reason"], REASON_WIDTH), str(count["old"]), str(count["new"])]
            for label, counts in groups for index, count in enumerate(counts)]
    if not rows:
        return ["Failure reasons", "  none on either side"]
    rows.insert(0, ["", "", *_count_headings(comparison["old"]["repeat"], comparison["new"]["repeat"])])
    widths = [max(len(row[column]) for row in rows) for column in range(4)]
    lines = [f"  {row[0]:<{widths[0]}}  {row[1]:<{widths[1]}}  {row[2]:>{widths[2]}}  {row[3]:>{widths[3]}}"
             for row in rows]
    # The heading shares its line with the two count columns.
    lines[0] = "Failure reasons" + lines[0][len("Failure reasons"):]
    return lines


def _count_headings(old_repeat: int, new_repeat: int) -> list:
    if old_repeat == new_repeat:
        return ["old", "new"]
    # Counts out of different numbers of runs are not comparable as they stand (review finding 5).
    return [f"old (of {old_repeat} per question)", f"new (of {new_repeat} per question)"]


def _caution(comparison: dict) -> str:
    old, new = comparison["old"]["repeat"], comparison["new"]["repeat"]
    if old == new:
        return f"{_runs(old)} on each side. {CAUTION}"
    return f"{_runs(old)} in old, {new} in new. {CAUTION}"


def _runs(repeat: int) -> str:
    return f"{repeat} run{'' if repeat == 1 else 's'} per question"
