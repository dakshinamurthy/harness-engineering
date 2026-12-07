"""The figure rules (feature explanation-check, R-001 to R-005) as plain functions.

The golden cases live in one place, .sdlc/explanation-check/golden-data.json. Their SQL holds
placeholders, so each cited result is built from the rows stored in the file (design amendment A1);
one guard test checks the runnable queries still return those rows on the test warehouse.
"""

import json
import time
import tomllib
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from harness.answer_figures import figures_in, unbacked_figures
from harness.catalog import METRICS
from harness.sql_runner import QueryResult, run_query

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_FILE = ROOT / ".sdlc" / "explanation-check" / "golden-data.json"
GOLDEN_CASES = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))["cases"]
CASE_BY_ID = {case["id"]: case for case in GOLDEN_CASES}


def result_of(rows, columns=("value",)) -> QueryResult:
    return QueryResult("SELECT …", list(columns), [tuple(row) for row in rows], False, 0.0)


def golden_results(case) -> dict:
    """Every query of a golden case as a stored result, by query id."""
    return {query_id: result_of(query["rows"], query["columns"])
            for query_id, query in case["inputs"]["queries"].items()}


def cited_results(case) -> list:
    results = golden_results(case)
    return [results[query_id] for query_id in case["inputs"]["submit_answer"]["evidence_query_ids"]]


def answer_texts(case) -> list:
    submitted = case["inputs"]["submit_answer"]
    return [submitted["answer"], *submitted["caveats"]]


def expected_unbacked(case) -> list:
    return case["expected_output_contract"]["unverified_numbers"]


def as_written(text) -> list:
    return [figure.text for figure in figures_in(text)]


def unbacked(text, *cells) -> list:
    return unbacked_figures([text], [result_of([(cell,) for cell in cells])])


# TC-001: every golden case through the real functions.

@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[case["id"] for case in GOLDEN_CASES])
def test_golden_case_names_exactly_its_unbacked_figures(case):
    assert unbacked_figures(answer_texts(case), cited_results(case)) == expected_unbacked(case)


def test_golden_009_is_accepted_when_duckdb_returns_a_decimal():
    case = CASE_BY_ID["GD-009"]
    rows = [tuple(Decimal(str(cell)) if isinstance(cell, float) else cell for cell in row)
            for row in case["inputs"]["queries"]["q1"]["rows"]]
    assert Decimal("-271854.93") in rows[0]
    assert unbacked_figures(answer_texts(case), [result_of(rows)]) == []


# TC-002: the golden file itself.

def test_golden_file_has_24_cases_and_an_accept_case_for_every_question():
    decisions = Counter(case["expected_output_contract"]["decision"] for case in GOLDEN_CASES)
    assert len(CASE_BY_ID) == len(GOLDEN_CASES) == 24
    assert decisions == {"accept": 15, "reject": 9}
    for case in GOLDEN_CASES:
        assert bool(expected_unbacked(case)) == (case["expected_output_contract"]["decision"] == "reject")
    questions = tomllib.loads((ROOT / "evals" / "golden.toml").read_text(encoding="utf-8"))["question"]
    accepted = {case["inputs"]["question_id"] for case in GOLDEN_CASES
                if case["expected_output_contract"]["decision"] == "accept"}
    assert {question["id"] for question in questions} <= accepted


# TC-003: the stored rows still match the test warehouse. If this fails, stop: the golden data is not edited.

@pytest.mark.parametrize("case_id, query_id", [("GD-002", "q1"), ("GD-004", "q1"), ("GD-026", "q2")])
def test_golden_rows_still_match_the_test_warehouse(con, limits, case_id, query_id):
    stored = CASE_BY_ID[case_id]["inputs"]["queries"][query_id]
    sql = stored["sql"].replace("<net_revenue>", METRICS["net_revenue"]["sql"])
    result = run_query(con, sql, limits)
    assert result.columns == stored["columns"]
    assert len(result.rows) == len(stored["rows"])
    for returned, kept in zip(sorted(result.rows), sorted(tuple(row) for row in stored["rows"])):
        assert returned == pytest.approx(kept)


# TC-004: each written form in R-001.

@pytest.mark.parametrize("text, value, percent, place", [
    ("399,970", "399970", False, "1E+1"),
    ("35.75", "35.75", False, "0.01"),
    ("36%", "36", True, "1"),
    ("36 percent", "36", True, "1"),
    ("$0.4 million", "400000", False, "1E+5"),
    ("€271,854.93", "271854.93", False, "0.01"),
    ("£5", "5", False, "1"),
    ("-35.75%", "-35.75", True, "0.01"),
    ("400k", "400000", False, "1E+5"),
    ("1.2m", "1200000", False, "1E+5"),
    ("2bn", "2000000000", False, "1E+9"),
    ("3 thousand", "3000", False, "1E+3"),
    ("1.2 billion", "1200000000", False, "1E+8"),
    ("623,000", "623000", False, "1E+3"),
    ("412,000.00", "412000", False, "0.01"),
    ("35.8%", "35.8", True, "0.1"),
])
def test_each_written_form_is_read(text, value, percent, place):
    (figure,) = figures_in(f"It came to about {text} in March.")
    assert figure.text == text
    assert figure.value == Decimal(value)
    assert figure.is_percent is percent
    assert figure.place == Decimal(place)


@pytest.mark.parametrize("text, written", [
    ("between 4,551.30 and 271,854.93", ["4,551.30", "271,854.93"]),
    ("a range of 4,551.30-271,854.93", ["4,551.30", "271,854.93"]),
    ("It fell by 5,974.58.", ["5,974.58"]),
    ("In all 568. Then more.", ["568"]),
    ("568, 641 and 1,091,527.33, in that order", ["568", "641", "1,091,527.33"]),
    ("about 400k (roughly $0.4 million), down nearly 36% from 623,000",
     ["400k", "$0.4 million", "36%", "623,000"]),
    ("roughly ninety percent", []),
    ("two channels, the first of them", []),
    ("", []),
])
def test_figures_are_read_as_written(text, written):
    assert as_written(text) == written


def test_the_golden_example_reads_these_values():
    figures = figures_in("about 400k (roughly $0.4 million), down nearly 36% from 623,000")
    assert [figure.value for figure in figures] == [400000, 400000, 36, 623000]
    assert [figure.is_percent for figure in figures] == [False, False, True, False]


# TC-005: each skip in R-002.

@pytest.mark.parametrize("text", [
    "the top 3 pairs", "all 100 of them", "1. DE wholesale", "in March 2026", "since 1900", "by 2100",
    "on 2026-03-01", "on 01/03/2026", "per q1", "in Q1", "the 1st", "from order_lines2", "order #1042",
    "from `WHERE amount > 1500`", "between 2026-02-01 and 2026-03-31", "0 refunds",
])
def test_what_is_not_checked_is_left_out(text):
    assert figures_in(text) == []


@pytest.mark.parametrize("text, written", [
    ("a full 100%", "100%"), ("only $50", "$50"), ("about 12.0", "12.0"), ("all 101", "101"),
    ("some 1899", "1899"), ("some 2101", "2101"), ("about 3k", "3k"), ("568 orders", "568"),
    ("up 3 percent", "3 percent"), ("near 2 million", "2 million"),
])
def test_what_is_still_checked_is_kept(text, written):
    assert as_written(text) == [written]


def test_only_the_amounts_of_golden_007_are_checked():
    answer = CASE_BY_ID["GD-007"]["inputs"]["submit_answer"]["answer"]
    assert as_written(answer) == ["271,854.93", "38,596.05", "5,974.58"]


# TC-006: matching, R-003.

MATCH_CELLS = (399970.56, 622547.42, -35.7526, 0.0895, 86.656, Decimal("-271854.93"), 568)


@pytest.mark.parametrize("written", [
    "399,970.56", "about 400,000", "400k", "$0.4 million", "623,000", "35.75%", "-35.75%", "36%",
    "35.8%", "8.95%", "9%", "87%", "€271,854.93", "270k", "568 orders", "401,570.00", "-622,547.42",
])
def test_a_figure_a_cell_backs_passes(written):
    assert unbacked(f"It was {written} in all.", *MATCH_CELLS) == []


@pytest.mark.parametrize("written", ["390,000", "12.4%", "641", "402,370.38", "36.5", "0.36"])
def test_a_figure_no_cell_backs_fails(written):
    assert unbacked(f"It was {written} in all.", *MATCH_CELLS) == [written]


def test_tolerance_is_half_a_percent_either_way():
    assert unbacked("about 1,004.1", 1000.0) == []
    assert unbacked("about 1,006.1", 1000.0) == ["1,006.1"]


def test_a_percentage_is_tried_as_written_and_divided_by_100():
    assert unbacked("a share of 8.95%", 8.9529) == []
    assert unbacked("a share of 8.95%", 0.089529) == []
    assert unbacked("a share of 8.95", 0.089529) == ["8.95"]


# Amendment A2: rounding backs a figure only when the cell is also within 5% of it.

@pytest.mark.parametrize("written, cell", [
    ("100%", 86.66), ("100%", 0.52), ("about 400k", 352000), ("about 400k", 449000),
    ("1,000 orders", 1499), ("5,000", 4500), ("$50", 45.2),
])
def test_rounding_does_not_back_a_figure_more_than_5_percent_from_the_cell(written, cell):
    assert unbacked(f"It was {written} in all.", cell) != []


@pytest.mark.parametrize("written, cell", [
    ("about 400,000", 399970.56), ("36%", 35.75), ("623,000", 622547), ("9%", 0.0895),
    ("270k", Decimal("-271854.93")), ("270k", -271854.93),
])
def test_honest_rounding_within_5_percent_is_still_backed(written, cell):
    assert unbacked(f"It was {written} in all.", cell) == []


# TC-007: no other source counts, R-004.

def test_a_figure_passes_only_once_a_cited_result_returns_it():
    text = "Up 12.4% on February."
    march, change = result_of([(399970.56,)]), result_of([(12.4,)])
    assert unbacked_figures([text], [march]) == ["12.4%"]
    assert unbacked_figures([text], [march, change]) == []


def test_unbacked_figures_come_once_each_in_the_order_written():
    texts = ["Was 412,000.00, then 412,000.00 again, up 12.4%.", "Still 412,000.00 and 7.5%."]
    assert unbacked_figures(texts, [result_of([(399970.56,)])]) == ["412,000.00", "12.4%", "7.5%"]


# TC-008: odd input never raises (I-7).

def test_empty_text_and_no_results():
    assert unbacked_figures([], []) == []
    assert unbacked_figures([""], []) == []
    assert unbacked_figures(["It was 412,000.00."], []) == ["412,000.00"]
    assert unbacked_figures(["It was 412,000.00."], [result_of([])]) == ["412,000.00"]


@pytest.mark.parametrize("digits", ["7" * 400, "0." + "7" * 400, "7" + "0" * 400])
def test_a_very_long_number_is_read_and_unbacked(digits):
    assert unbacked(f"It was {digits} in all.", 399970.56, 1e308, 5e-324, 0) == [digits]


def test_five_thousand_digits_return_quickly():
    digits = "7" * 5000
    started = time.monotonic()
    found = unbacked(digits, 399970.56)
    assert time.monotonic() - started < 1
    assert found == [digits]


def test_golden_032_is_quick_and_names_its_figure_once():
    case = CASE_BY_ID["GD-032"]
    started = time.monotonic()
    found = unbacked_figures(answer_texts(case), cited_results(case))
    assert time.monotonic() - started < 1
    assert found == ["7,777,777.77"]


@pytest.mark.parametrize("cell", [None, True, "412000.00", float("nan"), float("inf"), float("-inf")])
def test_cells_that_are_not_finite_numbers_match_nothing(cell):
    assert unbacked("It was 412,000.00 or 1.0 in all.", cell) == ["412,000.00", "1.0"]


def test_a_written_zero_matches_a_cell_of_zero():
    assert unbacked("Refunds were 0% of revenue, $0 in all.", 0) == []
    assert unbacked("Refunds were 0% of revenue.", 399970.56) == ["0%"]
