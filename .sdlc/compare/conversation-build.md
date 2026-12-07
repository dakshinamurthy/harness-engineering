# Compare command - build conversation

## 2026-12-07 — T-001 built (sandbox, headless)
- Seams: `compare(read_scorecard(old), read_scorecard(new))` for the numbers (misses layout); `render` for the text; `main()` with `sys.argv` patched for dispatch, exit code and no file written.
- Red: 11 new tests failed against a skeleton (`KeyError: 'questions'`, argparse "invalid choice: 'compare'"). Green: 11 passed; whole suite 136 passed.
- Files: `harness/compare.py` (new, 132 lines), `harness/__main__.py` (compare sub-command, dispatched before `load_config`), `tests/test_compare.py` (new). No existing test line changed.
- Followed tasks.md where the build brief differed: `check_comparable` exists as an accepting stub and `main()` already catches `CompareError` (exit 2); both get their tests in T-002.
- Left for T-002: `read_scorecard` does no checks, so a missing or malformed file is still a traceback; a scorecard with a zero `total` would divide by zero. Left for T-003: notices, failure reasons, string cleaning, docstring, README.
- Choices: `read_scorecard` returns the file's dict plus `file` (the path as typed, P-7); a zero change or difference prints without a sign (`0.0`); one extra test pins P-5 (2/3 → 1/3 is -33.3).
- tasks.md status and ticks were not edited (the sandbox may only append here).

## 2026-12-07 — T-002 built (sandbox, headless)
- Seams: `read_scorecard(path)` for each file refusal; `check_comparable(old, new)` for each pair refusal; `main()` with `sys.argv` patched for exit 2, one stderr line, empty stdout, no file written.
- Red: 32 new tests failed against T-001's module (`DID NOT RAISE CompareError`, `assert 0 == 2`, raw `FileNotFoundError`/`JSONDecodeError`/`KeyError`); 4 of them first failed on a test set-up slip (file already existed), were fixed and seen red again against the old module. Green: whole suite 169 passed.
- Files: `harness/compare.py` (236 lines), `tests/test_compare.py`. One existing test line changed: the `from harness.compare import` line gained `CompareError`; `import json` added. No assertion changed.
- Choices: missing fields are named by dotted path (`setup.graded_on`, `summary.per_question.<id>`, `runs[0].expected`); a zero `total` is `has no runs ('<name>.total' is 0)`; `[]` is `is not a scorecard (not a JSON object)`; a folder or unreadable file is `is not a scorecard (cannot be read)`; non-UTF-8 bytes count as not valid JSON; an empty "only in" side is left out of the different-questions line.
- Caught exceptions: `FileNotFoundError`, `OSError`, `UnicodeDecodeError`, `json.JSONDecodeError` only.
- Left open: value types are not checked (a `total` that is text, or a question id that is a list, would still be a traceback); `compare.py` has 64 lines left for T-003 under the 300 limit; file strings in messages are not cleaned until T-003.
- tasks.md status and ticks were not edited (the sandbox may only append here).

## 2026-12-07 — T-003 built (sandbox, headless)
- Seams: `compare(...)` data (`notices`, `failure_reasons`) for what is counted; `render` for wording, cleaning and block order; `read_scorecard`/`check_comparable` for type refusals; `main()` for exit code and the one stderr line.
- Step 0 (refactor, suite green at 169): rendering moved to new `harness/compare_text.py`, as the build brief directed. tasks.md says to stop and report before a split and D1 names one module: reported to the orchestrator as a difference to rule on.
- Red: 41 new tests failed on their own assertions (`KeyError: 'notices'`, `DID NOT RAISE CompareError`, `AttributeError: clean`, README section absent). Green: whole suite 211 passed. One assertion in a test written in this task was wrong (the text of a list) and was corrected.
- Files: `harness/compare.py` (265), `harness/compare_text.py` (new, 126), `harness/__main__.py` (docstring, import), `README.md`, `tests/test_compare.py`. Existing test lines changed: the `from harness.compare import ... render` line became two import lines (`render` from `harness.compare_text`), plus two new module imports. No assertion changed.
- Choices: `clean(value, limit=60)` lives in `compare.py` (so it still imports only json and pathlib) and is used by refusals and by `compare_text`; reasons cut to 120, other values to 60, a cut ends in `…`; paths are printed as typed, uncleaned (they are the user's arguments, not file content); commits print 7 characters; an empty value prints `(empty)`; a setup with no `limits` or `code` is still compared (commit unknown); each run row must now hold `passed` and `failure_reason`, and a summary `failure_reasons`; wrong types read `<file>: '<field>' is not a number | text | an object | true or false`.
- tasks.md status and ticks were not edited (the sandbox may only append here).

## 2026-12-07 — Review fix round, findings 1-7 (sandbox, headless)
- Red: 21 new test cases failed on their own assertions (`DID NOT RAISE CompareError`, `KeyError: 'usage_runs'`, `['1.1', '1.1', '+0.1']`, raw `ValueError`/`RecursionError`, `(nan vs nan)`, `(399971.0 vs None)`). Green: whole suite 233 passed.
- Files: `harness/compare.py` (299), `harness/compare_text.py` (155), `tests/test_compare.py`. No existing test line changed; no new module.
- 1 (A2): `_same_expected` uses `math.isclose(rel_tol=1e-9)` for two numbers (bool excluded), equality otherwise.
- 2: the printed difference is worked out in `compare_text._printed_diff` from the two rounded sides; `compare`'s `diff` stays the difference of the stored averages (commented in `_difference`).
- 3 (A3): each line gains `usage_runs` (`{side: {input_tokens, output_tokens}}`, counted from `runs`); the text adds ` (k/n)` when k is below that line's total and the average is not n/a.
- 4: `json.loads` hooks (`parse_constant`, `parse_float`, `parse_int` → `_finite`) refuse NaN, Infinity and any number too large for a float anywhere in the file; `_load` also catches `ValueError`, `RecursionError`, `OverflowError`; a tally needs whole `0 <= passed <= total` and averages not below 0.
- 5: with different repeats the failure-reason headings read `old (of 2 per question)`, `new (of 4 per question)`.
- 6: a listed question with no run rows is `<file>: question '<id>' has no runs` (checked after its summary entry, so the existing "is missing 'summary.per_question.<id>'" refusal still comes first); repeated ids are `<file>: 'setup.question_ids' lists a question more than once`.
- 7: both docstrings corrected (A1 cited).
- Room in compare.py came from `_expected` (one comprehension) and `_difference` (one return); it has 1 line left, so any further check there needs a user-approved split.
- Left as is: `-0.0` in a file still prints as `-0.0`; no notice for a summary that disagrees with its runs (user's decision).
