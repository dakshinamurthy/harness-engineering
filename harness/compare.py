"""Compare two scorecards: check the pair is fair to compare and work out what changed.

harness.compare_read loads and checks each file; harness.compare_text prints the result. The steps are
separate so tests assert on numbers, not on column spacing (.sdlc/compare/technical-design.md, D1, A1, A4).
"""

import math

# Re-exported so callers name one module for the whole comparison.
from harness.compare_read import FIGURES, REASON_WIDTH, CompareError, clean, read_scorecard  # noqa: F401

TOKEN_FIGURES = ("input_tokens", "output_tokens")  # Also a run row's keys: null when the run reported no usage (A3).


def check_comparable(old: dict, new: dict) -> None:
    """Raise CompareError when the two scorecards cannot be compared fairly (R-005 d, e, f)."""
    _check_same_questions(old["setup"]["question_ids"], new["setup"]["question_ids"])
    old_graded, new_graded = old["setup"]["graded_on"], new["setup"]["graded_on"]
    if old_graded != new_graded:
        raise CompareError(f"the two scorecards were graded differently (graded_on: {clean(old_graded)} vs {clean(new_graded)})")
    _check_same_data(old["setup"], new["setup"])
    old_expected, new_expected = _expected(old), _expected(new)
    for question_id in old["setup"]["question_ids"]:
        # A changed expected value is the only grading change a scorecard can show (P-3).
        if not _same_expected(old_expected[question_id], new_expected[question_id]):
            values = f"{clean(old_expected[question_id])} vs {clean(new_expected[question_id])}"
            raise CompareError(f"question '{clean(question_id)}' has a different expected value in each scorecard "
                               f"({values})")


def _check_same_data(old: dict, new: dict) -> None:
    """Refuse scorecards answered from different data: another source, or any question on another date (D-8)."""
    # A scorecard from before the metric layer has no data_source: it read the warehouse.
    old_source, new_source = old.get("data_source", "warehouse"), new.get("data_source", "warehouse")
    if old_source != new_source:
        raise CompareError(f"the two scorecards read different data (data_source: {clean(old_source)} vs "
                           f"{clean(new_source)})")
    old_dates, new_dates = old.get("as_of", {}), new.get("as_of", {})
    for question_id in old["question_ids"]:
        old_date, new_date = old_dates.get(question_id), new_dates.get(question_id)
        if old_date != new_date:
            raise CompareError(f"question '{clean(question_id)}' was answered as of a different date in each "
                               f"scorecard ({clean(old_date or 'none')} vs {clean(new_date or 'none')})")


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
               *_differing("repeat", {"repeat": old["repeat"]}, {"repeat": new["repeat"]}),
               *_differing("answer_checks", _answer_checks(old), _answer_checks(new)),
               *_differing("agent", _agent(old), _agent(new))]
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


def _agent(setup: dict) -> dict:
    """The agent version that wrote the scorecard."""
    # A scorecard from before the second version has no such key: the first version wrote it
    # (.sdlc/pydantic-agent/technical-design.md, D-4).
    return {"agent": setup.get("agent", "harness")}


def _answer_checks(setup: dict) -> dict:
    """The checks an answer had to pass, as the text the notice shows."""
    # A scorecard from before the text check has no such key: only the headline was checked then
    # (.sdlc/explanation-check/technical-design.md, D6).
    checks = setup.get("answer_checks", ["headline_value"])
    # As text, because compare_text prints a value as it is and would show a Python list. A hand-edited
    # value of any other type is shown too, never refused.
    text = ", ".join(str(check) for check in checks) if isinstance(checks, list) else str(checks)
    return {"answer_checks": text}


def _differing(group: str, old: dict, new: dict) -> list:
    """One notice per key whose value differs, named 'group.key' ('repeat' and 'answer_checks' stand alone)."""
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
