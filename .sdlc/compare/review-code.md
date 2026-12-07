# Code Review: Compare command

Date: 2026-12-07 · Branch: `feature/compare` (28d8ed9) vs `main` · Reviewer model: Opus 5.5 (independent sandbox; the build ran on another model) · Stack: backend (Python, pytest)

## TL;DR

- **Approve with comments.** Every figure a writer-made scorecard can hold prints correctly, every R-005 refusal fires, and nothing from a file reaches the terminal uncleaned. The finding that matters most: P-3's exact equality on `expected` refuses a fair pair when the warehouse's DOUBLE sum moves in its last digit. The committed baseline already stores `399970.5600000001`, and `compare` refuses that against `399970.56` (F1).
- Counts: Critical 0 · Major 0 · Minor 4 · Nit 3.
- Nothing has to change before the next phase. Under `phases.review`, each Minor finding needs a fix or your decision. F1 and F2 are a few lines each.

## Verdict: Approve with comments

## Summary

The diff matches the design and amendment A1. `compare.py` reads, checks and compares, and it owns `clean`. `compare_text.py` renders and imports only `FIGURES`, `REASON_WIDTH` and `clean` from it. `__main__` dispatches before `load_config` and catches `CompareError` only. The 86 compare tests are strong: they use the real writer, assert exact cells, exact messages and single-line stderr, and they check every string for escape characters. All 211 tests pass offline. The findings cover inputs the writer does not produce today (float noise, partial usage, hand-edited or hostile files) and two places where rounding prints figures that disagree with each other.

## Findings

| # | Severity | Category | File | Line | Finding | Suggestion |
|---|----------|----------|------|------|---------|------------|
| 1 | Minor | Correctness, refusal (R-005 f, P-3) · Stack: backend | `harness/compare.py` | 154-160 | `expected` is `float(SUM(...))` over DOUBLE columns (`evals.py:35`, `warehouse.py:40-41`), so its last bits depend on DuckDB's summation order. **Checked:** a pair with `399970.56` and `399970.5600000001` is refused with exit 2. The eval-baseline verify output shows the stored value really is `399970.5600000001`. Scenario: after a DuckDB upgrade, or on another machine, you compare a new scorecard with your baseline and get a refusal for a pair that is fair, with no way past it. NaN `expected` is refused even against the same file (`nan != nan`). | Compare numbers with `math.isclose(a, b, rel_tol=1e-9)`. That is far below the tightest golden tolerance (0.01, or 0.0 on an integer count), so a real change in `expected` is still refused. Keep exact equality for values that are not numbers. Add a test with the two values above. |
| 2 | Minor | Correctness, display (R-002, P-5) · Stack: backend | `harness/compare.py`; `harness/compare_text.py` | 210-214; 86-98 | The difference is worked out from the unrounded averages and then rounded, while each side is rounded on its own. **Checked:** steps 1.05 → 1.15 prints `1.1  1.1  +0.1`, and tokens 8654.5 → 8655.5 prints `8,654  8,656  +1`. Scenario: a reader sees two equal numbers with a change beside them, or a gap of 2 called +1. | Work out the printed difference from the two printed (rounded) values. Alternatively, print the sides at one more decimal than the difference. Add a test with the two pairs above. |
| 3 | Minor | Correctness, misleading figure (R-002, R-004) · Stack: backend | `harness/compare.py` | 197-201 | A token average covers only the runs that reported usage (`scorecard.py:112-117`), and the table does not say how many runs that was. **Checked:** old with usage on 1 of 3 runs and new with usage on 3 of 3 both print `100  100  0`. Scenario: runs that fail before the first response (for example a server that cannot be reached) report no usage, so a side with more early failures shows a token average over fewer runs, beside a side averaged over all of them. | Count the runs with usage per question from `runs`. When that count is below N on either side, print it beside the average (for example `100 (1/3)`), or add a notice naming the question. |
| 4 | Minor | Robustness, untrusted input (R-005 a "no traceback", SC-002) · Stack: backend | `harness/compare.py`; `harness/compare_text.py` | 50-63, 113-131; 89 | `_load` catches only `JSONDecodeError` and `UnicodeDecodeError`, but tasks.md promises `ValueError`. Tallies are type-checked but not checked for sense. **Checked**, each with a hand-made file: a 5000-digit integer gives a `ValueError` traceback, 100,000 nested `[` give a `RecursionError` traceback, and `avg_steps: 1e400`-sized integers or `passed: 10**400` give an `OverflowError` traceback, all with exit 1. `NaN` prints `nan  +nan`. `total: Infinity` prints `2/inf  -100.0 pt`. `passed: 5, total: -2` prints `5/-2  -350.0 pt`. `-0.0` prints as `-0.0`. A summary that says 7 `wrong number` while every run passed is printed as is. No file contents leak in any of these cases. | Catch `ValueError` and `RecursionError` in `_load`, and reject `NaN` and `Infinity` with `json.loads(..., parse_constant=...)`. In `_check_tally`, require whole numbers with 0 ≤ passed ≤ total and finite averages. Optionally, refuse a summary whose failed count (total − passed) does not match the failed rows in `runs`. One parametrized test. |
| 5 | Nit | Claim discipline (R-003) · Stack: backend | `harness/compare_text.py` | 101-115 | With different repeats, the failure-reason block prints raw counts with no N. **Checked:** repeat 2 against 4, with every run failing on both sides, prints `wrong number  2  4`. The table above it shows `0/2  0/4  0.0 pt` and the last line names both repeats, so the counts are correct, but the block on its own reads as "twice as many failures". | When the repeats differ, show the run count in the block's column headings (`old (of 2)`, `new (of 4)`), or print `2/2` and `4/4`. |
| 6 | Nit | Refusal wording, edge cases · Stack: backend | `harness/compare.py` | 157-169 | A question listed in `question_ids` with no runs on one side is refused as `different expected value … (1.0 vs None)`. Duplicate ids are not refused: `["a","a"]` against `["a"]` passes the check, and the same file twice prints row `a` twice. The writer cannot produce either case. | Word the missing case as "has no runs in <file>". Refuse `question_ids` that repeat an id. |
| 7 | Nit | Comments · Stack: backend | `harness/compare.py`; `harness/compare_text.py` | 1; 3-4 | The `compare.py` docstring still says "render it as text", which now happens in `compare_text.py`. The `compare_text.py` docstring cites D1 and D6, not A1, which is the decision that made the split. | Drop "render it as text" and cite A1. |

### Severity Definitions
- **Critical**: Must fix before merging. Security issue, data loss risk, or broken functionality.
- **Major**: Should fix. Significant quality concern, missing test coverage, or performance risk.
- **Minor**: Nice to fix. Style issue, minor improvement, or documentation gap.
- **Nit**: Optional. Cosmetic or preference-based suggestion.

### Numbers checked (the user's first priority)

| Figure / input | Result |
|---|---|
| `k/N`, points change | Worked out from the counts (P-5); 1/3 → 2/3 = `+33.3 pt`. An unequal N is fine: rates are compared, and both N show. Absurd tallies: F4. |
| Steps, tokens, seconds, differences | Correct to the stored average. Rounding disagreements: F2. Averages over different N: F3. A null on one side or both gives `n/a` for the value and the difference (TC-006). |
| Negative zero | A difference that rounds to zero prints unsigned (`compare_text.py:96`). A stored `-0.0` prints signed (F4). |
| Very large values | Commas are right up to float range. A traceback beyond it (F4). |
| Failure reasons, overall and per question | Overall comes from `summary`, per question from `runs` (D3). They always agree for a writer-made file. A hand-edited summary can disagree with the runs and nothing notices (F4). Counts are by full text, and long reasons are cut after counting (TC-020). |
| Question in `question_ids` with no runs | Its figures come from `summary`. The `expected` check gives a misleading message (F6). |

### Untrusted text checked

Every string from a file goes through `clean`: header names, notice fields and values, question ids, reasons, and every value in a refusal. `isprintable` also replaces bidi overrides (U+202E), zero-width characters and OSC sequences (checked: `m?evil??]0;t?`). Field names in refusals are constants or cleaned. Values that are not strings go through `str`, then `clean`. The only things printed unclean are paths as typed (accepted). Wide characters push the table out of alignment (cosmetic).

### Checked and fine

- **R-001 to R-009, D1 to D6, A1, P-1 to P-8:** each is implemented as written. Ids are compared as sets, and the same ids in another order are accepted (TC-012). P-2's check order holds. R-006: `compare.py` and `compare_text.py` name no `os`, `subprocess` or `load_config`, and `main()` returns before the config is loaded.
- **Claim discipline (R-003, I-7):** no verdict word, no sorting by change, a neutral `→` and `differs`, the fixed caution line last, and both repeat counts when they differ. Exit 0 whatever the result (Q-A). F5 is the only layout point.
- **Readable-code limits** (AST pass): the files are 265 and 126 lines. The longest new function is `_failure_reasons` (15 lines, complexity about 9). `main()` grew by one branch (about 9 to 10). The deepest nesting is 2, and no function takes more than 4 parameters. `_require`, `_typed` and `clean` each have several callers. Comments say why and cite D-, P- and R- ids. No exception is swallowed: `CompareError` is chained `from error`.
- **Module split:** one direction only (`compare_text` → `compare`). `clean` lives in `compare.py` because refusals need it before anything is rendered.
- **I-1, I-2, I-4, I-5:** `scorecard.py`, `evals.py` and `config.py` are unchanged, there is no new dependency, all tests run offline, and no existing test changed.
- **Architecture:** there is no `docs/architecture.md`. The README layer table gains a correct row. ADR 0001 holds: an incomplete scorecard is refused.

### [META] Meta-review

- **False negatives:** my first pass trusted `_typed` as a full guard. Probing with hostile JSON (big integers, deep nesting, NaN) found the tracebacks in F4. I also checked the real stored `expected` instead of assuming it is clean, which turned P-3 from a theoretical worry into F1.
- **False positives:** I dropped "the header prints the path uncleaned", "no CI" and "no tolerance in the scorecard" (all accepted). F5 and F6 were lowered to Nit because the writer cannot produce them or the table beside them already shows N.
- **Gaps:** see "Could not check".

## Coverage Assessment

### Requirements Coverage
| Requirement | Covered by Tests | Covered by Code | Gap |
|-------------|:----------------:|:---------------:|-----|
| R-001 | Yes | Yes | — |
| R-002 | Yes | Yes | Rounding (F2), N behind token averages (F3) |
| R-003 | Yes | Yes | Reason counts with unequal N (F5) |
| R-004 | Yes | Yes | — |
| R-005 | Yes | Yes | Float noise (F1), tracebacks on hostile files (F4) |
| R-006 | Yes | Yes | Proof below `main()` (P-4, accepted) |
| R-007 | Yes | Yes | — |
| R-008 | Yes | Yes | — |
| R-009 | Yes | Yes | — |

### Test Plan Coverage
| Test Case | Has Test | Test Passes | Notes |
|-----------|:--------:|:-----------:|-------|
| TC-001 to TC-008 | Yes | Yes | Assert exact cells. Untested: a difference that rounds to zero, and the cases in F2. |
| TC-009 to TC-015 | Yes | Yes | TC-014 uses whole numbers, so float noise is untested (F1). |
| TC-016 to TC-022 | Yes | Yes | TC-020 and TC-021 cover escapes in every block and in every refusal. |
| TC-M01 | Manual | Not run | Accepted: you have not yet compared two of your own scorecards. |

### Definition of done: `features.compare`

| Item | Met? |
|---|---|
| Shows, per question and overall, the change in pass rate, steps, tokens, seconds and failure reasons | Met (with F2 and F3 as caveats on display) |
| Refuses, with a clear message, an incomplete scorecard or two that cover different questions or were graded differently | Met. It also refuses fair pairs that differ by float noise (F1). |
| Needs no model and no key | Met (dispatch before `load_config`, tested with an unset key variable) |

## Verdict Rationale

There are no Critical or Major findings, and the security floor does not apply: no key, network, injection or file write is involved. Minor findings F1 to F4 each need a fix or your decision before `phases.review` is met. So the verdict is Approve, with comments.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Rationale | Files (representative) | Related Tasks | Notes for Reviewer |
|--------------|-----------|------------------------|---------------|--------------------|
| Group A: `harness compare` | One concern, about 1,140 lines with tests (about 430 without) | `harness/compare.py`, `harness/compare_text.py`, `harness/__main__.py`, `README.md`, `tests/test_compare.py` | T-001, T-002, T-003 | Read `check_comparable` and `_passes`/`_difference` first. |

### Cross-PR Concerns

- None (one PR).

### Files Out of Scope for PRs

- `evals/results/` (untracked, your own output) and `.sdlc/gemini-provider/goal-contract-changes.draft.yaml` (untracked, another feature): not part of this diff.

### Could not check

A comparison with two of your own scorecards (TC-M01). Whether `expected` really changes across DuckDB versions or machines: no eval was run. How the table looks in a real terminal: I checked the output with `cat -v` only.
